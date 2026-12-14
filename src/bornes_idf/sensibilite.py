"""Sensibilité de l'indicateur de besoin au poids des hybrides rechargeables.

Indicateur : voitures électriques équivalentes par point de charge public, par commune.
    voitures équivalentes = électriques + coefficient x hybrides rechargeables (parc SDES)
Le classement des 15 premières communes est comparé pour les coefficients 0, 0,5 et 1.

    python -m bornes_idf.sensibilite --brut data/brut --intermediaire data/intermediaire
"""

from __future__ import annotations

import argparse
from itertools import combinations
from pathlib import Path

import pandas as pd

COEFFICIENTS = (0.0, 0.5, 1.0)
COEFFICIENT_CENTRAL = 0.5
TAILLE_TOP = 15
ANNEE_PARC = 2026
CODE_PARIS = "75056"


def commune_sdes(codes: pd.Series) -> pd.Series:
    """Les arrondissements de Paris (751xx) regroupés en 75056, comme dans le SDES."""
    return codes.where(~codes.str.startswith("751", na=False), CODE_PARIS)


def points_par_commune(points: pd.DataFrame) -> pd.Series:
    """Points de charge du périmètre IDF retenu, par commune GPS (points sans IRIS exclus)."""
    retenus = points[points["idf_final"] & points["iris_final"].notna()]
    return commune_sdes(retenus["code_commune_gps"]).value_counts().rename("points")


def parc_rechargeable(sdes: pd.DataFrame, annee: int = ANNEE_PARC) -> pd.DataFrame:
    parc = sdes[sdes["annee"].eq(annee)]
    tableau = parc.pivot_table(
        index="geocode_commune", columns="carburant", values="numerateur", aggfunc="sum"
    )
    noms = parc.drop_duplicates("geocode_commune").set_index("geocode_commune")["libelle_commune"]
    return pd.DataFrame(
        {
            "nom": noms,
            "electriques": tableau["Électrique"].fillna(0),
            "hybrides": tableau["Hybride rechargeable"].fillna(0),
        }
    )


def indicateur(parc: pd.DataFrame, points: pd.Series, coefficient: float) -> pd.DataFrame:
    """Voitures équivalentes par point, communes ayant au moins un point de charge."""
    df = parc.join(points, how="left").fillna({"points": 0})
    df["equivalentes"] = df["electriques"] + coefficient * df["hybrides"]
    avec_points = df[df["points"].gt(0)].copy()
    avec_points["par_point"] = avec_points["equivalentes"] / avec_points["points"]
    avec_points["rang"] = avec_points["par_point"].rank(ascending=False, method="first").astype(int)
    return avec_points.sort_values("rang")


def comparer_tops(classements: dict[float, pd.DataFrame], taille: int = TAILLE_TOP) -> pd.DataFrame:
    """Nombre de communes du top qui changent entre deux coefficients."""
    tops = {c: set(t.index[:taille]) for c, t in classements.items()}
    lignes = []
    for a, b in combinations(tops, 2):
        lignes.append(
            {
                "coefficients": f"{a:g} et {b:g}",
                "communes_changees": len(tops[a] - tops[b]),
                "sorties": sorted(tops[a] - tops[b]),
                "entrees": sorted(tops[b] - tops[a]),
            }
        )
    return pd.DataFrame(lignes)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--brut", type=Path, required=True)
    parser.add_argument("--intermediaire", type=Path, required=True)
    parser.add_argument("--sortie", type=Path, default=Path("data/audit/sensibilite_hybrides.md"))
    args = parser.parse_args()

    points = points_par_commune(pd.read_parquet(args.intermediaire / "points_iris_idf.parquet"))
    parc = parc_rechargeable(pd.read_parquet(args.brut / "sdes_parc_vp_carburant_idf.parquet"))
    classements = {c: indicateur(parc, points, c) for c in COEFFICIENTS}
    comparaison = comparer_tops(classements)

    central = classements[COEFFICIENT_CENTRAL].head(TAILLE_TOP)
    rangs = {c: t["rang"] for c, t in classements.items()}
    lignes = [
        "| Rang (0,5) | Commune | Électriques | Hybrides | Points | Par point (0) | Par point (0,5) "
        + "| Par point (1) | Rang (0) | Rang (1) |",
        "|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for code, l in central.iterrows():
        par = {c: classements[c].loc[code, "par_point"] for c in COEFFICIENTS}
        lignes.append(
            f"| {l['rang']} | {l['nom']} ({code}) | {l['electriques']:.0f} | {l['hybrides']:.0f} "
            f"| {l['points']:.0f} | {par[0.0]:.1f} | {par[0.5]:.1f} | {par[1.0]:.1f} "
            f"| {rangs[0.0][code]} | {rangs[1.0][code]} |"
        )
    sans_points = parc.join(points, how="left").fillna({"points": 0})
    sans_points = sans_points[sans_points["points"].eq(0)]

    def noms(codes):
        return ", ".join(f"{parc.loc[c, 'nom']} ({c})" for c in codes) or "aucune"

    lignes_comparaison = [
        "| Coefficients comparés | Communes du top 15 qui changent | Sortent | Entrent |",
        "|---|---:|---|---|",
    ]
    for _, l in comparaison.iterrows():
        lignes_comparaison.append(
            f"| {l['coefficients'].replace('.', ',')} | {l['communes_changees']} "
            f"| {noms(l['sorties'])} | {noms(l['entrees'])} |"
        )
    texte = (
        "\n".join(lignes)
        + "\n\n"
        + "\n".join(lignes_comparaison)
        + f"\n\nCommunes sans aucun point de charge public : {len(sans_points)} "
        f"({sans_points['electriques'].sum():.0f} électriques, {sans_points['hybrides'].sum():.0f} hybrides).\n"
    )
    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    args.sortie.write_text(texte, encoding="utf-8")
    print(texte)


if __name__ == "__main__":
    main()
