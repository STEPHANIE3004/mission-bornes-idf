"""Géographie : table de passage des IRIS et rattachement GPS des points de charge.

Contours IGN : IRIS à moyenne échelle, édition 2026-01-01 (code_iris sur 9 caractères ;
une commune non découpée y forme un seul IRIS codé <commune>0000).
Recensement INSEE 2023 : géographie au 2025-01-01 ; les communes non découpées y sont
diffusées au niveau COM (code commune sur 5 caractères) et non IRIS.
"""

from __future__ import annotations

import geopandas as gpd
import pandas as pd

CRS_GPS = "EPSG:4326"
CRS_METRIQUE = "EPSG:2154"  # Lambert 93, pour les distances en mètres
TOLERANCE_METRES = (
    100  # point hors de tout IRIS : rattaché au plus proche s'il est à moins de 100 m
)
SUFFIXE_COMMUNE_NON_DECOUPEE = "0000"


def code_iris_insee_vers_ign(geo: pd.Series, objet: pd.Series) -> pd.Series:
    """Code IRIS IGN correspondant à une ligne INSEE (IRIS tel quel, COM + 0000)."""
    return geo.where(objet.eq("IRIS"), geo + SUFFIXE_COMMUNE_NON_DECOUPEE)


def table_passage_iris(geos_insee: pd.DataFrame, contours: pd.DataFrame) -> pd.DataFrame:
    """Passage entre les zones INSEE 2023 (GEO, GEO_OBJECT) et les IRIS IGN 2026.

    statut : identique, commune_non_decoupee, absent_ign (zone INSEE sans contour),
    absent_insee (contour sans données INSEE).
    """
    insee = geos_insee[["GEO", "GEO_OBJECT"]].drop_duplicates().copy()
    insee["code_iris"] = code_iris_insee_vers_ign(insee["GEO"], insee["GEO_OBJECT"])
    ign = contours[["code_iris", "code_insee"]].drop_duplicates()
    table = insee.merge(ign, on="code_iris", how="outer", indicator=True)
    table["statut"] = (
        table["_merge"]
        .astype(str)
        .map({"left_only": "absent_ign", "right_only": "absent_insee", "both": "identique"})
    )
    non_decoupee = table["statut"].eq("identique") & table["GEO_OBJECT"].eq("COM")
    table.loc[non_decoupee, "statut"] = "commune_non_decoupee"
    colonnes = ["code_iris", "code_insee", "GEO", "GEO_OBJECT", "statut"]
    return table[colonnes].rename(columns={"code_insee": "code_commune_2026"})


def rattacher_points(
    points: pd.DataFrame,
    contours: gpd.GeoDataFrame,
    tolerance_metres: float = TOLERANCE_METRES,
) -> pd.DataFrame:
    """IRIS et commune de chaque point d'après ses coordonnées (colonnes longitude, latitude).

    methode : dans_iris (point dans un contour), proche (contour à moins de la tolérance),
    hors_idf (aucun contour assez proche), sans_coordonnees.
    """
    resultat = points[["longitude", "latitude"]].copy()
    resultat["code_iris"] = pd.NA
    resultat["code_commune_gps"] = pd.NA
    resultat["methode"] = "sans_coordonnees"
    resultat["distance_m"] = float("nan")

    valides = points["longitude"].notna() & points["latitude"].notna()
    if not valides.any():
        return resultat.astype({"code_iris": "str", "code_commune_gps": "str"})

    geo_points = gpd.GeoDataFrame(
        index=points.index[valides],
        geometry=gpd.points_from_xy(
            points.loc[valides, "longitude"], points.loc[valides, "latitude"]
        ),
        crs=CRS_GPS,
    ).to_crs(CRS_METRIQUE)
    zones = contours[["code_iris", "code_insee", "geometry"]].to_crs(CRS_METRIQUE)

    dedans = gpd.sjoin(geo_points, zones, how="left", predicate="within")
    dedans = dedans[~dedans.index.duplicated(keep="first")]  # un point sur une limite commune
    trouves = dedans["code_iris"].notna()
    index_trouves = dedans.index[trouves]
    resultat.loc[index_trouves, "code_iris"] = dedans.loc[trouves, "code_iris"]
    resultat.loc[index_trouves, "code_commune_gps"] = dedans.loc[trouves, "code_insee"]
    resultat.loc[index_trouves, "methode"] = "dans_iris"
    resultat.loc[index_trouves, "distance_m"] = 0.0

    restants = geo_points.loc[dedans.index[~trouves]]
    resultat.loc[restants.index, "methode"] = "hors_idf"
    if len(restants):
        proches = gpd.sjoin_nearest(
            restants, zones, how="left", max_distance=tolerance_metres, distance_col="distance_m"
        )
        proches = proches[~proches.index.duplicated(keep="first")]
        ok = proches["code_iris"].notna()
        index_ok = proches.index[ok]
        resultat.loc[index_ok, "code_iris"] = proches.loc[ok, "code_iris"]
        resultat.loc[index_ok, "code_commune_gps"] = proches.loc[ok, "code_insee"]
        resultat.loc[index_ok, "methode"] = "proche"
        resultat.loc[index_ok, "distance_m"] = proches.loc[ok, "distance_m"]
    return resultat
