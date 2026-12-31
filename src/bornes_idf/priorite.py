"""Phase 2 : besoin par quartier (IRIS) et répartition de 100 nouveaux points de charge.

Besoin d'un IRIS = voitures électriques équivalentes de la commune x part de ses ménages
motorisés sans place de stationnement réservée, projeté à 2028.
Pression d'un quartier = besoin à 800 m / (points de charge à 800 m + LISSAGE), corrigée par la
saturation observée. Les stations sont placées une par une là où la pression est la plus forte,
et chaque station ajoutée fait baisser la pression autour d'elle.

    python -m bornes_idf.priorite --brut data/brut --intermediaire data/intermediaire \
        --collecte data/collecte --sortie data/resultats
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import duckdb
import geopandas as gpd
import numpy as np
import pandas as pd

from bornes_idf.geo import CRS_GPS, CRS_METRIQUE, code_iris_insee_vers_ign
from bornes_idf.saturation import occupation_par_point, saturation_par_commune

REQUETE = Path(__file__).resolve().parents[2] / "sql" / "indicateurs_commune.sql"
NB_POINTS = 100
POINTS_PAR_STATION = 2
RAYON_M = 800  # environ 10 minutes à pied
RAYON_RAPIDE_M = 3000
LISSAGE = 2  # évite qu'un quartier presque vide sans borne écrase le classement
BORNES_SATURATION = (0.75, 1.25)
SCENARIOS = {"prudent": 0.5, "central": 1.0, "haut": 1.5}  # part de la hausse 2025-2026 prolongée
COEF_HYBRIDE = 0.5
SEUIL_FLOTTE = (
    1.9  # voitures par ménage motorisé ; au-dessus, des flottes d'entreprise y sont comptées
)
VARIANTES = {
    "Scénario prudent": {"scenario": "prudent"},
    "Scénario haut": {"scenario": "haut"},
    "Hybrides comptés 0": {"coef": 0.0},
    "Hybrides comptés 1": {"coef": 1.0},
    "Rayon 500 m": {"rayon": 500},
    "Rayon 1 200 m": {"rayon": 1200},
    "Sans la saturation": {"saturation": False},
    "Sans correction des flottes": {"flottes": False},
}


def indicateurs_commune(sdes, zones, points, coef: float = COEF_HYBRIDE) -> pd.DataFrame:
    with duckdb.connect() as con:
        for nom, table in (("sdes", sdes), ("zones", zones), ("points", points)):
            con.register(nom, table)
        return con.execute(REQUETE.read_text(encoding="utf-8"), {"coef": coef}).df()


def corriger_flottes(communes: pd.DataFrame) -> pd.DataFrame:
    """Remplace le parc électrique des communes où sont immatriculées des flottes d'entreprise.

    Poissy, Guyancourt ou Roissy comptent bien plus de voitures que leurs ménages n'en ont. On y
    applique le nombre de voitures électriques par ménage motorisé du reste du département.
    """
    df = communes.copy()
    df["flotte"] = df["voitures"] / df["menages_motorises"] > SEUIL_FLOTTE
    departement = df["code_commune"].str[:2]
    saines = df[~df["flotte"]].groupby(departement[~df["flotte"]])
    for annee in ("eq_2025", "eq_2026"):
        df[f"{annee}_brut"] = df[annee]
        taux = departement.map(saines[annee].sum() / saines["menages_motorises"].sum())
        corrige = np.minimum(df[annee], taux * df["menages_motorises"])
        df[annee] = df[annee].where(~df["flotte"], corrige)
    return df


def projeter_2028(communes: pd.DataFrame, scenario: str) -> pd.Series:
    """Prolonge la hausse de 2025 à 2026 sur deux ans (jamais sous le parc de 2026)."""
    hausse = (communes["eq_2026"] - communes["eq_2025"]).clip(lower=0)
    return communes["eq_2026"] + 2 * SCENARIOS[scenario] * hausse


def besoin_par_iris(zones, communes, scenario: str = "central") -> pd.DataFrame:
    """Voitures électriques équivalentes qui dépendent de la recharge publique, par IRIS."""
    c = communes.assign(eq_2028=projeter_2028(communes, scenario)).set_index("code_commune")
    df = zones[["code_iris", "code_commune", "rp_voit1p", "rp_garl"]].copy()
    sans_place = (df["rp_voit1p"] - df["rp_garl"]).clip(lower=0)
    motorises = df["code_commune"].map(c["menages_motorises"])
    part = (sans_place / motorises).where(motorises.gt(0), 0).fillna(0)
    df["besoin_2026"] = part * df["code_commune"].map(c["eq_2026"])
    df["besoin_2028"] = part * df["code_commune"].map(c["eq_2028"])
    return df


def voisinage(a: np.ndarray, b: np.ndarray, rayon: float) -> np.ndarray:
    """Matrice booléenne : b[j] est à moins de rayon mètres de a[i]."""
    return np.hypot(a[:, None, 0] - b[None, :, 0], a[:, None, 1] - b[None, :, 1]) <= rayon


def facteur_saturation(saturation: pd.Series) -> pd.Series:
    """1 à la moyenne régionale, borné pour qu'une mesure imparfaite ne décide pas seule."""
    return (saturation / saturation.mean()).clip(*BORNES_SATURATION).fillna(1.0)


def placer_stations(besoin, offre, voisins, facteur, stations: int) -> tuple[list, list]:
    """Placement glouton : à chaque tour, la station va au quartier le plus sous pression."""
    points = offre.astype(float).copy()
    choix, pressions = [], []
    for _ in range(stations):
        pression = besoin / (points + LISSAGE) * facteur
        i = int(np.argmax(pression))
        choix.append(i)
        pressions.append(float(pression[i]))
        points += voisins[i] * POINTS_PAR_STATION
    return choix, pressions


class Donnees:
    """Charge les tables une seule fois, pour rejouer le calcul avec d'autres hypothèses."""

    def __init__(self, brut: Path, intermediaire: Path, collecte: Path) -> None:
        points = pd.read_parquet(intermediaire / "points_iris_idf.parquet")
        self.points = points[points["idf_final"] & points["iris_final"].notna()].drop_duplicates(
            "id_pdc_itinerance"
        )
        zones = pd.read_parquet(intermediaire / "insee_zones_2023.parquet")
        zones["code_iris"] = code_iris_insee_vers_ign(zones["GEO"], zones["GEO_OBJECT"])
        zones["code_commune"] = zones["code_iris"].str[:5]
        contours = gpd.read_parquet(brut / "ign_contours_iris_2026_idf.parquet")
        contours = contours.to_crs(CRS_METRIQUE)
        contours["centre"] = contours.representative_point()
        noms = contours[["code_iris", "nom_iris", "nom_commune", "centre"]]
        self.zones = zones.merge(noms, on="code_iris", how="inner").reset_index(drop=True)
        self.contours = contours
        self.sdes = pd.read_parquet(brut / "sdes_parc_vp_carburant_idf.parquet")
        self.xy = np.array([(p.x, p.y) for p in self.zones["centre"]])
        geo = gpd.GeoSeries.from_xy(self.points["longitude"], self.points["latitude"], crs=CRS_GPS)
        geo = geo.to_crs(CRS_METRIQUE)
        self.xy_points = np.column_stack([geo.x, geo.y])
        occupation, self.passages = occupation_par_point(collecte)
        self.occupation = occupation
        self.saturation = saturation_par_commune(occupation, self.points)


def calculer(
    d: Donnees, scenario="central", coef=COEF_HYBRIDE, rayon=RAYON_M, saturation=True, flottes=True
):
    communes = indicateurs_commune(
        d.sdes,
        d.zones[["code_commune", "rp_voit1p", "rp_garl"]],
        d.points[["code_commune_gps", "puissance_kw", "idf_final", "iris_final"]],
        coef,
    )
    if flottes:
        communes = corriger_flottes(communes)
    iris = besoin_par_iris(d.zones, communes, scenario)
    iris[["nom_iris", "nom_commune"]] = d.zones[["nom_iris", "nom_commune"]]
    voisins = voisinage(d.xy, d.xy, rayon)
    iris["besoin_proche"] = voisins @ iris["besoin_2028"].to_numpy()
    iris["points_proches"] = voisinage(d.xy, d.xy_points, rayon).sum(axis=1)
    sat = iris["code_commune"].map(d.saturation["saturation"])
    sat = sat.fillna(
        iris["code_commune"]
        .str[:2]
        .map(d.saturation.groupby("departement_final")["saturation"].mean())
    )
    iris["saturation"] = sat
    iris["facteur"] = facteur_saturation(sat) if saturation else 1.0
    iris["pression"] = iris["besoin_proche"] / (iris["points_proches"] + LISSAGE) * iris["facteur"]
    choix, pressions = placer_stations(
        iris["besoin_proche"].to_numpy(),
        iris["points_proches"].to_numpy(),
        voisins,
        iris["facteur"].to_numpy(),
        NB_POINTS // POINTS_PAR_STATION,
    )
    ordre = pd.DataFrame({"i": choix, "pression_au_choix": pressions})
    ordre["rang"] = range(1, len(ordre) + 1)
    plan = ordre.groupby("i").agg(rang=("rang", "min"), stations=("rang", "size"))
    plan["points_recommandes"] = plan["stations"] * POINTS_PAR_STATION
    plan = plan.join(iris).sort_values("rang")
    rapides = d.points["puissance_kw"].ge(50).to_numpy()
    plan["rapides_3km"] = voisinage(
        d.xy[plan.index.to_numpy()], d.xy_points[rapides], RAYON_RAPIDE_M
    ).sum(axis=1)
    plan["puissance"] = np.where(plan["rapides_3km"].eq(0), "rapide, 50 kW", "lente, 7 à 22 kW")
    return communes, iris, plan.reset_index(drop=True)


def recouvrement(a: pd.DataFrame, b: pd.DataFrame, cle: str) -> float:
    """Part des points recommandés placés dans les mêmes zones par les deux calculs."""
    pa, pb = (t.groupby(cle)["points_recommandes"].sum() for t in (a, b))
    return float(pd.concat([pa, pb], axis=1).fillna(0).min(axis=1).sum() / pa.sum())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for nom in ("brut", "intermediaire", "collecte", "sortie"):
        parser.add_argument(f"--{nom}", type=Path, required=True)
    args = parser.parse_args()
    d = Donnees(args.brut, args.intermediaire, args.collecte)
    communes, iris, plan = calculer(d)
    lignes, plans = [], [plan]
    for nom, options in VARIANTES.items():
        autre = calculer(d, **options)[2]
        plans.append(autre)
        lignes.append(
            {
                "variante": nom,
                "memes_quartiers": recouvrement(plan, autre, "code_iris"),
                "memes_communes": recouvrement(plan, autre, "code_commune"),
            }
        )
    # Solidité : dans combien de calculs sur 9 la commune reçoit-elle au moins une station ?
    retenues = pd.concat([pd.Series(p["code_commune"].unique()) for p in plans]).value_counts()
    plan["solidite"] = plan["code_commune"].map(retenues)
    args.sortie.mkdir(parents=True, exist_ok=True)
    communes = communes.merge(
        d.saturation.drop(columns="departement_final"),
        left_on="code_commune",
        right_index=True,
        how="left",
    )
    communes.to_csv(args.sortie / "indicateurs_commune.csv", index=False)
    iris.to_csv(args.sortie / "indicateurs_iris.csv", index=False)
    plan.to_csv(args.sortie / "recommandation_100_points.csv", index=False)
    pd.DataFrame(lignes).to_csv(args.sortie / "sensibilite.csv", index=False)
    bilan = {
        "passages": len(d.passages),
        "premier_passage": str(d.passages.min()),
        "dernier_passage": str(d.passages.max()),
        "points_observes": int(d.occupation["observations"].ge(10).sum()),
        "occupation_moyenne": float(
            d.occupation["occupees"].sum() / d.occupation["observations"].sum()
        ),
        "besoin_2026": float(iris["besoin_2026"].sum()),
        "besoin_2028": float(iris["besoin_2028"].sum()),
        "points_charge": int(communes["points_charge"].sum()),
    }
    (args.sortie / "bilan.json").write_text(json.dumps(bilan, indent=1), encoding="utf-8")
    print(json.dumps(bilan, indent=1))
    print(pd.DataFrame(lignes).to_string())


if __name__ == "__main__":
    main()
