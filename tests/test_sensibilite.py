"""Tests de l'analyse de sensibilité au poids des hybrides rechargeables."""

import pandas as pd

from bornes_idf.sensibilite import (
    commune_sdes,
    comparer_tops,
    indicateur,
    parc_rechargeable,
    points_par_commune,
)


def test_arrondissements_regroupes_en_paris():
    assert commune_sdes(pd.Series(["75101", "75120", "92012"])).tolist() == [
        "75056",
        "75056",
        "92012",
    ]


def test_points_par_commune_ignore_les_points_sans_iris_ou_hors_idf():
    points = pd.DataFrame(
        {
            "idf_final": [True, True, True, False],
            "iris_final": ["751010101", "751200101", None, "920120101"],
            "code_commune_gps": ["75101", "75120", "75101", "92012"],
        }
    )
    assert points_par_commune(points).to_dict() == {"75056": 2}


def parc_exemple():
    sdes = pd.DataFrame(
        {
            "geocode_commune": ["A", "A", "B", "B", "C", "C"],
            "libelle_commune": ["Alpha", "Alpha", "Beta", "Beta", "Gamma", "Gamma"],
            "annee": [2026] * 6,
            "carburant": ["Électrique", "Hybride rechargeable"] * 3,
            "numerateur": [100, 0, 50, 200, 10, 10],
        }
    )
    return parc_rechargeable(sdes)


def test_indicateur_selon_le_coefficient():
    points = pd.Series({"A": 1, "B": 1}, name="points")  # C n'a aucun point : exclu
    sans_hybrides = indicateur(parc_exemple(), points, 0.0)
    avec_hybrides = indicateur(parc_exemple(), points, 1.0)
    assert sans_hybrides.index.tolist() == ["A", "B"]  # 100 contre 50
    assert avec_hybrides.index.tolist() == ["B", "A"]  # 250 contre 100
    assert avec_hybrides.loc["B", "par_point"] == 250
    assert "C" not in sans_hybrides.index


def test_comparer_tops_compte_les_communes_qui_changent():
    points = pd.Series({"A": 1, "B": 1}, name="points")
    classements = {c: indicateur(parc_exemple(), points, c) for c in (0.0, 1.0)}
    comparaison = comparer_tops(classements, taille=1).iloc[0]
    assert comparaison["communes_changees"] == 1
    assert comparaison["sorties"] == ["A"] and comparaison["entrees"] == ["B"]
