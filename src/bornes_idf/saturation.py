"""Saturation : part du temps où les points de charge actifs sont occupés.

La collecte n'écrit que les changements. Pour chaque passage, on reconstruit donc l'état de
tous les points (photo complète du matin, puis changements), et on ne garde que les points
actifs, en service et dont l'occupation est connue.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from bornes_idf.collecte import est_actif

OBSERVATIONS_MIN = 10  # par point : en dessous, sa part d'occupation n'est pas fiable
POINTS_MIN = 5  # par commune : en dessous, on prend la valeur du département


def etats_par_passage(jour: pd.DataFrame):
    """Pour une journée, donne (instant, état de tous les points connus) à chaque passage."""
    jour = jour.sort_values("horodatage_collecte", kind="stable")
    courant = None
    for instant, lignes in jour.groupby("horodatage_collecte", sort=True):
        lignes = lignes.set_index("id_pdc_itinerance")
        if courant is None:
            courant = lignes
        else:
            courant = pd.concat([courant.drop(lignes.index, errors="ignore"), lignes])
        yield instant, courant


def observations_utiles(etat: pd.DataFrame, instant) -> pd.Series:
    """1 si occupé, 0 si libre, pour les points actifs en service (les autres sont exclus)."""
    garde = (
        est_actif(etat["horodatage"], instant)
        & etat["etat_pdc"].eq("en_service")
        & etat["occupation_pdc"].isin(["libre", "occupe"])
    )
    return etat.loc[garde, "occupation_pdc"].eq("occupe").astype(int)


def occupation_par_point(dossier: Path) -> tuple[pd.DataFrame, pd.DatetimeIndex]:
    """Une ligne par point (observations, occupées, part) et la liste des passages."""
    morceaux, passages = [], []
    for fichier in sorted(dossier.glob("*.parquet")):
        for instant, etat in etats_par_passage(pd.read_parquet(fichier)):
            passages.append(instant)
            morceaux.append(observations_utiles(etat, instant))
    cumul = pd.concat(morceaux).groupby(level=0).agg(observations="size", occupees="sum")
    cumul["part_occupee"] = cumul["occupees"] / cumul["observations"]
    return cumul, pd.DatetimeIndex(passages)


def saturation_par_commune(occupation: pd.DataFrame, points: pd.DataFrame) -> pd.DataFrame:
    """Part moyenne d'occupation par commune, remplacée par le département si trop peu de points."""
    fiables = occupation[occupation["observations"].ge(OBSERVATIONS_MIN)]
    df = points.set_index("id_pdc_itinerance")[["code_commune_gps", "departement_final"]].join(
        fiables["part_occupee"], how="inner"
    )
    departement = df.groupby("departement_final")["part_occupee"].mean()
    commune = df.groupby("code_commune_gps")["part_occupee"].agg(
        points_observes="size", part_commune="mean"
    )
    communes = points.dropna(subset=["code_commune_gps"]).groupby("code_commune_gps")
    resultat = communes["departement_final"].first().to_frame().join(commune)
    resultat["points_observes"] = resultat["points_observes"].fillna(0).astype(int)
    assez = resultat["points_observes"].ge(POINTS_MIN)
    resultat["saturation"] = resultat["part_commune"].where(
        assez, resultat["departement_final"].map(departement)
    )
    resultat["source_saturation"] = assez.map({True: "commune", False: "departement"})
    return resultat.drop(columns=["part_commune"])
