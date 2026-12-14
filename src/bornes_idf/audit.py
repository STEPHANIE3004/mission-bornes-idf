"""Audit qualité des sources de la mission, limité à l'Île-de-France.

Chaque contrôle produit un constat : problème, nombre de lignes concernées, décision.
Le rattachement GPS des points de charge vers les IRIS est fait ici aussi.

    python -m bornes_idf.audit --brut data/brut --sortie docs/02_audit_qualite.md
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import geopandas as gpd
import pandas as pd

from bornes_idf import config
from bornes_idf.collecte import convertir_horodatages, est_actif
from bornes_idf.geo import rattacher_points, table_passage_iris
from bornes_idf.reference import ajouter_departement, code_postal_depuis_adresse
from bornes_idf.telechargement import lire_csv

# Seuils des contrôles
PUISSANCE_MAX_KW = 400  # au-delà : valeur aberrante (souvent des watts au lieu de kW)
PUISSANCE_MIN_KW = 1.3  # en deçà : aucune borne réelle ne délivre si peu
DATE_SERVICE_MIN = pd.Timestamp("2010-01-01")  # pas de réseau public de recharge avant
HORODATAGE_ANCIEN_JOURS = 30
BOITE_IDF = {"lon": (1.3, 3.7), "lat": (48.0, 49.35)}  # boîte large pour repérer les candidats
RP_FRAGILE = 50  # IRIS de moins de 50 résidences principales : indicateurs instables
VARIATION_SUSPECTE = 0.5  # variation trimestrielle de plus de 50 % (base d'au moins 50 voitures)
BASE_VARIATION = 50
ETATS_PDC = {"en_service", "hors_service", "inconnu"}
OCCUPATIONS_PDC = {"libre", "occupe", "reserve", "inconnu"}

COLONNES_STATIQUE_AUDIT = [
    *config.COLONNES_STATIQUE,
    "id_station_itinerance",
    "nbre_pdc",
    "date_mise_en_service",
]

FICHIERS = {
    "statique": "irve_statique_2026-12-14.csv",
    "dynamique": "irve_dynamique_2026-12-14.csv",
    "ore": "ore_voitures_idf.parquet",
    "insee": "insee_logement_iris_2023_idf.parquet",
    "ign": "ign_contours_iris_2026_idf.parquet",
    "sdes": "sdes_parc_vp_carburant_idf.parquet",
}


@dataclass
class Constat:
    source: str
    controle: str
    probleme: str
    lignes: int
    total: int
    decision: str


def constat(source, controle, probleme, masque_ou_nombre, total, decision) -> Constat:
    lignes = (
        int(masque_ou_nombre.sum()) if hasattr(masque_ou_nombre, "sum") else int(masque_ou_nombre)
    )
    return Constat(source, controle, probleme, lignes, int(total), decision)


# --- IRVE statique ------------------------------------------------------------------


def statut_localisation(
    dep_insee: pd.Series, dep_postal: pd.Series, dep_gps: pd.Series
) -> pd.Series:
    """Confronte les trois indices de département : code INSEE, code postal, coordonnées GPS.

    coherent      : le GPS est d'accord avec tous les indices déclarés présents
    gps_seul      : aucun indice déclaré, le GPS fait foi
    gps_confirme  : INSEE et code postal en désaccord, le GPS en confirme un
    gps_contredit : INSEE et code postal d'accord entre eux, le GPS les contredit (GPS faux)
    ambigu        : un seul indice déclaré, en désaccord avec le GPS
    sans_gps      : le point n'est rattaché à aucun IRIS d'IDF
    """
    i, c, g = dep_insee, dep_postal, dep_gps
    accord_i, accord_c = i.eq(g).fillna(False), c.eq(g).fillna(False)
    a_i, a_c = i.notna(), c.notna()
    statut = pd.Series("ambigu", index=g.index, dtype="str")
    statut[~a_i & ~a_c] = "gps_seul"
    statut[(accord_i | ~a_i) & (accord_c | ~a_c) & (a_i | a_c)] = "coherent"
    statut[a_i & a_c & i.ne(c) & (accord_i | accord_c)] = "gps_confirme"
    statut[a_i & a_c & i.eq(c) & ~accord_i] = "gps_contredit"
    statut[g.isna()] = "sans_gps"
    return statut


GPS_FIABLE = ("coherent", "gps_seul", "gps_confirme")


def preparer_statique(statique: pd.DataFrame, contours: gpd.GeoDataFrame) -> pd.DataFrame:
    """Lignes candidates IDF (département déclaré IDF ou coordonnées dans la boîte IDF),
    avec le rattachement GPS vers IRIS et commune."""
    df = ajouter_departement(statique)
    df["longitude"] = pd.to_numeric(df["consolidated_longitude"], errors="coerce")
    df["latitude"] = pd.to_numeric(df["consolidated_latitude"], errors="coerce")
    df["puissance_kw"] = pd.to_numeric(df["puissance_nominale"], errors="coerce")
    for colonne in ("date_mise_en_service", "date_maj"):
        df[colonne] = pd.to_datetime(df[colonne], errors="coerce", format="mixed")

    dans_boite = df["longitude"].between(*BOITE_IDF["lon"]) & df["latitude"].between(
        *BOITE_IDF["lat"]
    )
    df["dep_idf_declare"] = df["departement"].isin(config.DEPARTEMENTS_IDF)
    df = df[df["dep_idf_declare"] | dans_boite].copy()

    rattachement = rattacher_points(df, contours)
    df[["code_iris", "code_commune_gps", "methode", "distance_m"]] = rattachement[
        ["code_iris", "code_commune_gps", "methode", "distance_m"]
    ]
    df["departement_gps"] = df["code_commune_gps"].str[:2]
    df["idf_gps"] = df["code_iris"].notna()

    dep_insee = df["departement"].where(df["source_departement"].eq("insee"))
    dep_postal = code_postal_depuis_adresse(df["adresse_station"]).str[:2]
    df["statut_localisation"] = statut_localisation(dep_insee, dep_postal, df["departement_gps"])
    df["gps_fiable"] = df["statut_localisation"].isin(GPS_FIABLE)
    # Département retenu : le GPS s'il est fiable, sinon le département déclaré
    df["departement_final"] = df["departement_gps"].where(df["gps_fiable"], df["departement"])
    df["idf_final"] = df["departement_final"].isin(config.DEPARTEMENTS_IDF)
    df["iris_final"] = df["code_iris"].where(df["gps_fiable"])
    return df


def audit_statique(
    df: pd.DataFrame, date_releve: pd.Timestamp, communes_2026: set[str]
) -> list[Constat]:
    s = "IRVE statique"
    ref = df[df["dep_idf_declare"]]  # périmètre de la phase 0 (référence IDF)
    n = len(ref)
    p = ref["puissance_kw"]
    service, maj = ref["date_mise_en_service"], ref["date_maj"]
    insee = ref["code_commune"]
    code_postal = ref["adresse_station"].str.extract(r"\b(\d{5})\b(?!.*\b\d{5}\b)")[0]
    return [
        constat(
            s,
            "Doublons",
            "Identifiant id_pdc_itinerance répété",
            ref["id_pdc_itinerance"].duplicated(),
            n,
            "Garder la ligne la plus récente (date_maj)",
        ),
        constat(
            s,
            "Doublons",
            "Plusieurs points de charge aux mêmes coordonnées exactes (même station)",
            ref.duplicated(["longitude", "latitude"]),
            n,
            "Normal : une station regroupe plusieurs points. Aucun retrait",
        ),
        constat(
            s,
            "Coordonnées",
            "Longitude ou latitude vide",
            ref["longitude"].isna() | ref["latitude"].isna(),
            n,
            "Point non rattachable : exclu des analyses par IRIS, gardé au total départemental",
        ),
        constat(
            s,
            "Coordonnées",
            "Coordonnées signalées « incorrectes » par la consolidation (ordre lon/lat "
            "corrigé par transport.data.gouv.fr)",
            ref["consolidated_is_lon_lat_correct"].str.lower().ne("true"),
            n,
            "Pas d'exclusion : 99,8 % de ces points se rattachent à un IRIS cohérent",
        ),
        constat(
            s,
            "Coordonnées",
            "Département déclaré IDF mais coordonnées hors IDF (aucun IRIS à moins de 100 m)",
            ref["methode"].eq("hors_idf"),
            n,
            "GPS faux (adresse en IDF) : point gardé dans son département, sans IRIS",
        ),
        constat(
            s,
            "Localisation",
            "Coordonnées en IDF, sans code INSEE ni code postal (oublié par la phase 0)",
            ~df["dep_idf_declare"] & df["statut_localisation"].eq("gps_seul"),
            len(df),
            "Ajouté au périmètre IDF : seul indice disponible",
        ),
        constat(
            s,
            "Localisation",
            "Coordonnées en IDF, code INSEE et code postal hors IDF (GPS d'un autre point)",
            ~df["dep_idf_declare"] & df["statut_localisation"].eq("gps_contredit"),
            len(df),
            "Non ajouté : les deux indices déclarés concordent, le GPS est faux",
        ),
        constat(
            s,
            "Localisation",
            "Coordonnées en IDF, code INSEE faux mais code postal d'accord avec le GPS",
            df["statut_localisation"].eq("gps_confirme")
            & df["departement"].ne(df["departement_gps"]),
            len(df),
            "Le département GPS fait foi",
        ),
        constat(
            s,
            "Localisation",
            "Dans l'IDF déclarée : GPS en désaccord avec INSEE et code postal concordants",
            ref["statut_localisation"].eq("gps_contredit"),
            n,
            "GPS jugé faux : département déclaré gardé, pas d'IRIS",
        ),
        constat(
            s,
            "Localisation",
            "Un seul indice déclaré, en désaccord avec le GPS",
            df["idf_final"] & df["statut_localisation"].eq("ambigu"),
            len(df),
            "Département déclaré gardé, pas d'IRIS (à revoir à la main si nombreux)",
        ),
        constat(
            s,
            "Puissance",
            "Puissance vide ou nulle",
            p.isna() | p.le(0),
            n,
            "Puissance inconnue : exclue de l'indicateur de puissance",
        ),
        constat(
            s,
            "Puissance",
            f"Puissance supérieure à {PUISSANCE_MAX_KW} kW (480 à 700 kW : puissance de "
            "station partagée, pas de watts saisis en kW)",
            p.gt(PUISSANCE_MAX_KW),
            n,
            f"Gardée, plafonnée à {PUISSANCE_MAX_KW} kW par point dans l'indicateur de puissance",
        ),
        constat(
            s,
            "Puissance",
            f"Puissance entre 0 et {PUISSANCE_MIN_KW} kW",
            p.gt(0) & p.lt(PUISSANCE_MIN_KW),
            n,
            "Mise à vide (valeur impossible pour une borne)",
        ),
        constat(
            s,
            "Dates",
            "Date de mise en service vide",
            service.isna(),
            n,
            "Sans effet sur l'offre actuelle ; non utilisée pour l'ancienneté",
        ),
        constat(
            s,
            "Dates",
            "Date de mise en service dans le futur",
            service.gt(date_releve),
            n,
            "Point compté (il est déclaré), date mise à vide",
        ),
        constat(
            s,
            "Dates",
            f"Date de mise en service avant {DATE_SERVICE_MIN:%Y}",
            service.lt(DATE_SERVICE_MIN),
            n,
            "Date mise à vide (saisie fautive probable)",
        ),
        constat(
            s,
            "Dates",
            "Date de mise à jour antérieure à la mise en service",
            maj.lt(service),
            n,
            "Signalé, sans correction",
        ),
        constat(
            s,
            "Code commune",
            "Code INSEE vide ou invalide",
            insee.isna(),
            n,
            "Commune retrouvée par les coordonnées GPS",
        ),
        constat(
            s,
            "Code commune",
            "Code INSEE absent de la géographie 2026 (75056 Paris entier pour 1 008, "
            "codes postaux, ancienne commune 93059)",
            insee.notna() & ~insee.isin(communes_2026),
            n,
            "Commune retrouvée par les coordonnées GPS",
        ),
        constat(
            s,
            "Code commune",
            "Code INSEE égal au code postal de l'adresse et différent de la commune GPS",
            insee.notna() & insee.eq(code_postal) & insee.ne(ref["code_commune_gps"]),
            n,
            "Confirme le choix de la phase 0 : code commune par les coordonnées GPS",
        ),
        constat(
            s,
            "Code commune",
            "Code INSEE valide mais différent de la commune GPS",
            insee.isin(communes_2026)
            & ref["code_commune_gps"].notna()
            & insee.ne(ref["code_commune_gps"]),
            n,
            "La commune GPS fait foi",
        ),
    ]


CATEGORIES_RATTACHEMENT = {
    "coherent": "iris_coherent",
    "gps_confirme": "iris_coherent",
    "gps_seul": "iris_gps_seul",
    "gps_contredit": "sans_iris",
    "ambigu": "sans_iris",
    "sans_gps": "sans_iris",
}


def bilan_rattachement(df: pd.DataFrame) -> pd.DataFrame:
    """Rattachement GPS -> IRIS par département retenu, sur le périmètre IDF final."""
    final = df[df["idf_final"]]
    categorie = final["statut_localisation"].map(CATEGORIES_RATTACHEMENT)
    tableau = pd.crosstab(final["departement_final"], categorie)
    for colonne in ("iris_coherent", "iris_gps_seul", "sans_iris"):
        if colonne not in tableau:
            tableau[colonne] = 0
    tableau = tableau[["iris_coherent", "iris_gps_seul", "sans_iris"]]
    phase0 = df[df["dep_idf_declare"]].groupby("departement").size()
    tableau.insert(0, "phase0", phase0.reindex(tableau.index).fillna(0).astype(int))
    tableau.loc["IDF"] = tableau.sum()
    tableau["total"] = tableau[["iris_coherent", "iris_gps_seul", "sans_iris"]].sum(axis=1)
    tableau["rattaches"] = tableau["iris_coherent"] + tableau["iris_gps_seul"]
    tableau["taux"] = tableau["rattaches"] / tableau["total"]
    tableau["communes_retrouvees"] = tableau["rattaches"]  # l'IRIS donne aussi la commune
    return tableau


# --- IRVE dynamique -----------------------------------------------------------------


def audit_dynamique(brut: pd.DataFrame, ids_idf: set[str], instant: datetime) -> list[Constat]:
    s = "IRVE dynamique"
    df = brut[brut["id_pdc_itinerance"].str.strip().isin(ids_idf)].copy()
    n = len(df)
    h = convertir_horodatages(df["horodatage"])
    sans_fuseau = ~df["horodatage"].str.contains(r"(?:Z|[+-]\d{2}:?\d{2})$", regex=True, na=False)
    avance = (h - pd.Timestamp(instant)).dt.total_seconds() / 60
    avance_max = max(float(avance[sans_fuseau].max()), 0.0) if sans_fuseau.any() else 0.0
    plus_recent = df.assign(h=h).sort_values("h").drop_duplicates("id_pdc_itinerance", keep="last")
    actifs = est_actif(plus_recent["h"], instant)
    return [
        constat(
            s,
            "Doublons",
            "Identifiant répété dans le même fichier",
            df["id_pdc_itinerance"].duplicated(),
            n,
            "Garder le relevé à l'horodatage le plus récent",
        ),
        constat(s, "Dates", "Horodatage illisible", h.isna(), n, "Ligne ignorée"),
        constat(
            s,
            "Dates",
            "Horodatage sans fuseau horaire (hors schéma)",
            sans_fuseau & h.notna(),
            n,
            f"Vérifié en UTC : aucun n'est en avance de plus de {avance_max:.0f} min sur la collecte "
            "(en heure de Paris, les plus récents le seraient de 30 à 60 min)",
        ),
        constat(
            s,
            "Dates",
            "Horodatage sans fuseau en avance de 30 à 70 min sur la collecte (signe d'une heure de Paris)",
            sans_fuseau & avance.between(30, 70),
            n,
            "Aucune correction si nul ; sinon interpréter en heure de Paris",
        ),
        constat(
            s,
            "Dates",
            "Horodatage dans le futur (plus d'une heure)",
            h.gt(pd.Timestamp(instant) + pd.Timedelta(hours=1)),
            n,
            "Point jugé non actif",
        ),
        constat(
            s,
            "Dates",
            f"Horodatage de plus de {HORODATAGE_ANCIEN_JOURS} jours",
            h.lt(pd.Timestamp(instant) - pd.Timedelta(days=HORODATAGE_ANCIEN_JOURS)),
            n,
            "Point non actif : exclu de la saturation",
        ),
        constat(
            s,
            "Fraîcheur",
            "Point non actif (horodatage de plus de 24 h)",
            ~actifs,
            len(plus_recent),
            "Exclu de la saturation, gardé pour l'offre",
        ),
        constat(
            s,
            "Valeurs",
            "etat_pdc hors des valeurs du schéma",
            ~df["etat_pdc"].str.strip().str.lower().isin(ETATS_PDC),
            n,
            "Traité comme inconnu",
        ),
        constat(
            s,
            "Valeurs",
            "occupation_pdc hors des valeurs du schéma",
            ~df["occupation_pdc"].str.strip().str.lower().isin(OCCUPATIONS_PDC),
            n,
            "Traité comme inconnu",
        ),
    ]


# --- Agence ORE et SDES -------------------------------------------------------------

CODES_FICTIFS = ("997", "999")  # NON IDENTIFIE et FORAINS


def audit_ore(ore: pd.DataFrame, communes_2026: set[str]) -> list[Constat]:
    s = "Agence ORE"
    n = len(ore)
    fictif = ore["codgeo"].str[2:].isin(CODES_FICTIFS)
    hors_cog = ~ore["codgeo"].isin(communes_2026) & ~fictif
    el, vp = ore["nb_vp_rechargeables_el"], ore["nb_vp"]
    serie = ore.sort_values(["codgeo", "date_arrete"])
    precedent = serie.groupby("codgeo")["nb_vp_rechargeables_el"].shift()
    variation = (serie["nb_vp_rechargeables_el"] / precedent - 1).abs()
    saut = precedent.ge(BASE_VARIATION) & variation.gt(VARIATION_SUSPECTE)
    nb_dates = ore["date_arrete"].nunique()
    return [
        constat(
            s,
            "Doublons",
            "Couple commune et date répété",
            ore.duplicated(["codgeo", "date_arrete"]),
            n,
            "Aucun cas",
        ),
        constat(
            s,
            "Code commune",
            "Codes fictifs NON IDENTIFIE (xx997) et FORAINS (xx999)",
            fictif,
            n,
            "Exclus (non localisables, moins de 0,1 % du parc électrique)",
        ),
        constat(
            s,
            "Code commune",
            "Ancienne commune : 93059 Pierrefitte (fusion dans 93066 Saint-Denis), "
            "95282 Gouzangrez (fusionnée), 75056 PARIS ND",
            hors_cog,
            n,
            "Recodées vers la commune 2026 et additionnées ; 75056 ND exclu (10 voitures)",
        ),
        constat(
            s,
            "Cohérence",
            "Voitures électriques plus nombreuses que les voitures",
            el.gt(vp),
            n,
            "Aucun cas",
        ),
        constat(
            s,
            "Secret statistique",
            "Valeurs de 1 à 4 voitures électriques (pas de masquage apparent)",
            el.between(1, 4),
            n,
            "Gardées : pas de seuil de secret dans ce jeu",
        ),
        constat(
            s,
            "Secret statistique",
            "Communes de moins de 5 voitures au total",
            vp.lt(5) & ~fictif,
            n,
            "Gardées, sans effet notable",
        ),
        constat(
            s,
            "Dates",
            f"Calendrier irrégulier : {nb_dates} dates, trimestres de fin 2025 et début 2026 "
            "remplacés par le 31/01/2026 et le 31/08/2026",
            ore["date_arrete"].isin(["2026-01-31", "2026-08-31"]),
            n,
            "Évolution sur un an calculée entre le 30/09/2024 et le 30/09/2025",
        ),
        constat(
            s,
            "Cohérence",
            f"Saut trimestriel de plus de {VARIATION_SUSPECTE:.0%} "
            f"(base d'au moins {BASE_VARIATION} voitures électriques)",
            saut,
            n,
            "Signalé ; lissage à décider en phase 2",
        ),
    ]


def comparer_ore_sdes(ore: pd.DataFrame, sdes: pd.DataFrame) -> dict:
    """Compare ORE au 31/12/2024 et SDES au 01/01/2025, commune par commune."""
    o = ore[ore["date_arrete"].eq("2024-12-31")].set_index("codgeo")
    parc = sdes[sdes["annee"].eq(2025)].pivot_table(
        index="geocode_commune", columns="carburant", values="numerateur", aggfunc="sum"
    )
    j = o.join(parc, how="inner")
    electrique = j["Électrique"]
    rechargeable = j["Électrique"] + j["Hybride rechargeable"]
    total = parc.sum(axis=1).reindex(j.index)
    return {
        "communes": len(j),
        "ore_el": int(j["nb_vp_rechargeables_el"].sum()),
        "sdes_electrique": int(electrique.sum()),
        "sdes_hybride_rechargeable": int(j["Hybride rechargeable"].sum()),
        "rapport_median_ore_sur_electrique": float(
            (j["nb_vp_rechargeables_el"] / electrique).median()
        ),
        "rapport_median_ore_sur_rechargeables": float(
            (j["nb_vp_rechargeables_el"] / rechargeable).median()
        ),
        "rapport_median_parc_ore_sur_sdes": float((j["nb_vp"] / total).median()),
        "flottes": j.assign(rapport=j["nb_vp"] / total)
        .sort_values("nb_vp", ascending=False)
        .head(5)[["libgeo", "nb_vp", "rapport"]],
    }


def audit_ore_definition(comparaison: dict) -> list[Constat]:
    s = "Agence ORE"
    c = comparaison
    return [
        constat(
            s,
            "Définition",
            "nb_vp_rechargeables_el inclut les hybrides rechargeables : rapport médian "
            f"{c['rapport_median_ore_sur_rechargeables']:.2f} avec électriques + hybrides SDES, "
            f"{c['rapport_median_ore_sur_electrique']:.2f} avec électriques seules",
            c["communes"],
            c["communes"],
            "Utiliser le SDES (électriques et hybrides séparés) ; ORE pour la tendance trimestrielle",
        ),
        constat(
            s,
            "Définition",
            "Stock immatriculé, pas parc en circulation : rapport médian "
            f"{c['rapport_median_parc_ore_sur_sdes']:.2f} avec le SDES ; flottes rattachées au siège "
            "(Rueil-Malmaison, Clichy, Noisy-le-Grand : plus de 4 fois le parc réel)",
            c["communes"],
            c["communes"],
            "Ne pas utiliser ORE pour les volumes par commune",
        ),
    ]


def audit_sdes(sdes: pd.DataFrame, communes_2026: set[str]) -> list[Constat]:
    s = "SDES parc"
    n = len(sdes)
    return [
        constat(
            s,
            "Doublons",
            "Triplet commune, année, carburant répété",
            sdes.duplicated(["geocode_commune", "annee", "carburant"]),
            n,
            "Aucun cas",
        ),
        constat(
            s,
            "Code commune",
            "Paris diffusé en un seul code 75056 (pas d'arrondissement)",
            sdes["geocode_commune"].eq("75056"),
            n,
            "Indicateurs voitures de Paris calculés pour Paris entier, puis répartis par arrondissement "
            "selon les ménages motorisés INSEE",
        ),
        constat(
            s,
            "Code commune",
            "Code absent de la géographie 2026 (hors 75056)",
            ~sdes["geocode_commune"].isin(communes_2026) & sdes["geocode_commune"].ne("75056"),
            n,
            "Aucun cas",
        ),
        constat(
            s, "Valeurs", "Nombre de véhicules vide", sdes["numerateur"].isna(), n, "Compté comme 0"
        ),
        constat(
            s,
            "Secret statistique",
            "Valeurs de 1 à 4 véhicules",
            sdes["numerateur"].between(1, 4),
            n,
            "Gardées : pas de masquage",
        ),
    ]


# --- INSEE et IGN -------------------------------------------------------------------

DIMENSIONS_INSEE = ["L_STAY", "TDW", "NRG_SRC", "CARS", "CARPARK", "NOR", "TSH", "BUILD_END", "UFS"]


def indicateurs_insee(insee: pd.DataFrame) -> pd.DataFrame:
    """Une ligne par zone INSEE avec les variables utiles (équivalents des P_RP_*)."""
    rp = insee[insee["OCS"].eq("DW_MAIN") & insee["RP_MEASURE"].eq("DWELLINGS")]

    def mesure(nom, **filtre):
        masque = pd.Series(True, index=rp.index)
        for dim in DIMENSIONS_INSEE:
            masque &= rp[dim].eq(filtre.get(dim, "_T"))
        return rp[masque].groupby("GEO")["valeur"].sum().rename(nom)

    zones = (
        rp[["GEO", "GEO_OBJECT", "TYP_IRIS", "LAB_IRIS"]].drop_duplicates("GEO").set_index("GEO")
    )
    tableau = pd.concat(
        [
            zones,
            mesure("rp"),
            mesure("rp_garl", CARPARK="1"),
            mesure("rp_voit1p", CARS="C_GE1"),
            mesure("rp_maison", TDW="1"),
            mesure("rp_appart", TDW="2"),
        ],
        axis=1,
    )
    return tableau.reset_index()


def audit_insee(tableau: pd.DataFrame, passage: pd.DataFrame) -> list[Constat]:
    s = "INSEE logement 2023"
    n = len(tableau)
    marge = 0.5  # les valeurs sont pondérées (décimales) : tolérance d'arrondi
    variables = ["rp", "rp_garl", "rp_voit1p", "rp_maison", "rp_appart"]
    return [
        constat(s, "Doublons", "Zone (GEO) répétée", tableau["GEO"].duplicated(), n, "Aucun cas"),
        constat(
            s,
            "Valeurs",
            "Variable utile manquante pour la zone",
            tableau[variables].isna().any(axis=1),
            n,
            "Zone exclue du calcul du besoin",
        ),
        constat(
            s,
            "Cohérence",
            "Ménages avec emplacement réservé plus nombreux que les ménages",
            tableau["rp_garl"].gt(tableau["rp"] + marge),
            n,
            "Aucun cas",
        ),
        constat(
            s,
            "Cohérence",
            "Ménages motorisés plus nombreux que les ménages",
            tableau["rp_voit1p"].gt(tableau["rp"] + marge),
            n,
            "Aucun cas",
        ),
        constat(
            s,
            "Cohérence",
            "Maisons et appartements plus nombreux que les résidences principales",
            (tableau["rp_maison"] + tableau["rp_appart"]).gt(tableau["rp"] + marge),
            n,
            "Aucun cas",
        ),
        constat(
            s,
            "Petites valeurs",
            f"Zone de moins de {RP_FRAGILE} résidences principales (IRIS d'activité, "
            "divers ou très petites communes)",
            tableau["rp"].lt(RP_FRAGILE),
            n,
            "Gardée, mais indicateurs en taux non interprétés seuls (regroupés à la commune)",
        ),
        constat(
            s,
            "Valeurs",
            "Valeurs décimales (données pondérées du recensement)",
            tableau["rp"].mod(1).ne(0),
            n,
            "Normal : arrondi seulement à l'affichage",
        ),
        constat(
            s,
            "Millésime",
            "Zone INSEE (géographie 2025) sans contour IGN 2026",
            passage["statut"].eq("absent_ign"),
            len(passage),
            "Aucun cas : géographies identiques",
        ),
        constat(
            s,
            "Millésime",
            "Contour IGN 2026 sans données INSEE 2023",
            passage["statut"].eq("absent_insee"),
            len(passage),
            "Aucun cas",
        ),
        constat(
            s,
            "Millésime",
            "Commune non découpée : COM côté INSEE, IRIS <commune>0000 côté IGN",
            passage["statut"].eq("commune_non_decoupee"),
            len(passage),
            "Rapprochées par la table de passage",
        ),
    ]


def audit_ign(contours: gpd.GeoDataFrame) -> list[Constat]:
    s = "IGN contours IRIS"
    n = len(contours)
    return [
        constat(
            s, "Doublons", "code_iris répété", contours["code_iris"].duplicated(), n, "Aucun cas"
        ),
        constat(
            s,
            "Géométrie",
            "Géométrie vide ou invalide",
            contours.geometry.is_empty | ~contours.geometry.is_valid,
            n,
            "Aucun cas",
        ),
        constat(
            s,
            "Code commune",
            "Paris découpé en 20 arrondissements (751xx), pas de code 75056",
            contours["code_insee"].str.startswith("751"),
            n,
            "Les arrondissements sont gardés ; regroupés en 75056 pour joindre le SDES",
        ),
    ]


# --- Rapport ------------------------------------------------------------------------


def nombre(n) -> str:
    return f"{int(n):_}".replace("_", " ")


def tableau_constats(constats: list[Constat]) -> str:
    lignes = [
        "| Source | Contrôle | Problème | Lignes concernées | Décision |",
        "|---|---|---|---:|---|",
    ]
    for c in constats:
        part = f" ({c.lignes / c.total:.1%})" if c.total and c.lignes else ""
        lignes.append(
            f"| {c.source} | {c.controle} | {c.probleme} | {nombre(c.lignes)} / {nombre(c.total)}{part} "
            f"| {c.decision} |"
        )
    return "\n".join(lignes) + "\n"


def tableau_rattachement(bilan: pd.DataFrame) -> str:
    lignes = [
        "| Dép. | Points phase 0 | Points retenus | IRIS, GPS confirmé | IRIS, GPS seul indice "
        + "| Sans IRIS | Taux de rattachement |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for dep, l in bilan.iterrows():
        g = "**" if dep == "IDF" else ""
        lignes.append(
            f"| {g}{dep}{g} | {nombre(l['phase0'])} | {nombre(l['total'])} | {nombre(l['iris_coherent'])} "
            f"| {nombre(l['iris_gps_seul'])} | {nombre(l['sans_iris'])} | {g}{l['taux']:.2%}{g} |"
        )
    return "\n".join(lignes) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--brut", type=Path, required=True)
    parser.add_argument("--intermediaire", type=Path, default=Path("data/intermediaire"))
    parser.add_argument("--resultats", type=Path, default=Path("data/audit"))
    args = parser.parse_args()
    b = {k: args.brut / v for k, v in FICHIERS.items()}

    instant = datetime.fromtimestamp(b["dynamique"].stat().st_mtime, tz=UTC)
    contours = gpd.read_parquet(b["ign"])
    communes_2026 = set(contours["code_insee"])
    insee = pd.read_parquet(b["insee"])
    ore = pd.read_parquet(b["ore"])
    sdes = pd.read_parquet(b["sdes"])

    statique = preparer_statique(lire_csv(b["statique"], COLONNES_STATIQUE_AUDIT), contours)
    passage = table_passage_iris(insee, contours)
    zones_insee = indicateurs_insee(insee)
    comparaison = comparer_ore_sdes(ore, sdes)
    ids_idf = set(statique.loc[statique["dep_idf_declare"], "id_pdc_itinerance"].str.strip())

    constats = [
        *audit_statique(statique, pd.Timestamp(instant.date()), communes_2026),
        *audit_dynamique(lire_csv(b["dynamique"], config.COLONNES_DYNAMIQUE), ids_idf, instant),
        *audit_ore(ore, communes_2026),
        *audit_ore_definition(comparaison),
        *audit_sdes(sdes, communes_2026),
        *audit_insee(zones_insee, passage),
        *audit_ign(contours),
    ]
    bilan = bilan_rattachement(statique)

    for dossier in (args.intermediaire, args.resultats):
        dossier.mkdir(parents=True, exist_ok=True)
    colonnes_points = [
        "id_pdc_itinerance",
        "departement",
        "dep_idf_declare",
        "code_commune",
        "longitude",
        "latitude",
        "puissance_kw",
        "code_iris",
        "code_commune_gps",
        "methode",
        "distance_m",
        "statut_localisation",
        "gps_fiable",
        "departement_final",
        "idf_final",
        "iris_final",
    ]
    statique[colonnes_points].to_parquet(
        args.intermediaire / "points_iris_idf.parquet", index=False
    )
    passage.to_parquet(args.intermediaire / "table_passage_iris.parquet", index=False)
    zones_insee.to_parquet(args.intermediaire / "insee_zones_2023.parquet", index=False)
    pd.DataFrame([asdict(c) for c in constats]).to_csv(args.resultats / "constats.csv", index=False)
    bilan.to_csv(args.resultats / "rattachement.csv")
    (args.resultats / "constats.md").write_text(tableau_constats(constats), encoding="utf-8")
    (args.resultats / "rattachement.md").write_text(tableau_rattachement(bilan), encoding="utf-8")

    print(tableau_constats(constats))
    print(tableau_rattachement(bilan))
    print({k: v for k, v in comparaison.items() if k != "flottes"})
    print(comparaison["flottes"].to_string())
    print(passage["statut"].value_counts().to_string())


if __name__ == "__main__":
    main()
