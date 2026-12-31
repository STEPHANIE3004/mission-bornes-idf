import numpy as np
import pandas as pd
import pytest

from bornes_idf.priorite import (
    besoin_par_iris,
    corriger_flottes,
    facteur_saturation,
    indicateurs_commune,
    placer_stations,
    projeter_2028,
    recouvrement,
)
from bornes_idf.saturation import etats_par_passage, observations_utiles


def test_sql_repartit_paris_et_compte_les_hybrides_pour_moitie():
    sdes = pd.DataFrame(
        [
            ("75056", 2025, "Électrique", 80.0),
            ("75056", 2026, "Électrique", 100.0),
            ("75056", 2026, "Hybride rechargeable", 40.0),
            ("75056", 2026, "Essence", 60.0),
        ],
        columns=["geocode_commune", "annee", "carburant", "numerateur"],
    )
    zones = pd.DataFrame(
        {"code_commune": ["75101", "75102"], "rp_voit1p": [100.0, 300.0], "rp_garl": [40.0, 350.0]}
    )
    points = pd.DataFrame(
        {
            "code_commune_gps": ["75102"] * 2,
            "puissance_kw": [7.0, 150.0],
            "idf_final": True,
            "iris_final": "x",
        }
    )
    r = indicateurs_commune(sdes, zones, points).set_index("code_commune")
    assert r.loc["75101", "eq_2026"] == pytest.approx(30)  # un quart de 100 + 0,5 x 40
    assert r["voitures"].sum() == pytest.approx(200)
    assert r["menages_sans_place"].tolist() == [60, 0]  # jamais négatif
    assert r["points_charge"].tolist() == [0, 2]
    assert r.loc["75102", "part_rapide"] == pytest.approx(0.5)


def test_flottes_ramenees_au_taux_du_departement():
    c = pd.DataFrame(
        {
            "code_commune": ["78001", "78002"],
            "menages_motorises": [100.0, 100.0],
            "voitures": [150.0, 400.0],
            "eq_2025": [8.0, 80.0],
            "eq_2026": [10.0, 90.0],
        }
    )
    r = corriger_flottes(c)
    assert r["flotte"].tolist() == [False, True]
    assert r["eq_2026"].tolist() == [10.0, 10.0]
    assert r["eq_2026_brut"].tolist() == [10.0, 90.0]


def test_projection_prolonge_la_hausse_sans_jamais_baisser():
    c = pd.DataFrame({"eq_2025": [100.0, 100.0], "eq_2026": [120.0, 90.0]})
    assert projeter_2028(c, "central").tolist() == [160.0, 90.0]
    assert projeter_2028(c, "prudent").tolist() == [140.0, 90.0]


def test_besoin_iris_selon_les_menages_sans_place():
    communes = pd.DataFrame(
        {
            "code_commune": ["92001"],
            "menages_motorises": [200.0],
            "eq_2025": [50.0],
            "eq_2026": [50.0],
        }
    )
    zones = pd.DataFrame(
        {
            "code_iris": ["a", "b"],
            "code_commune": "92001",
            "rp_voit1p": [100.0, 100.0],
            "rp_garl": [20.0, 120.0],
        }
    )
    assert besoin_par_iris(zones, communes)["besoin_2028"].tolist() == [20.0, 0.0]


def test_placement_tient_compte_des_stations_deja_placees():
    besoin, offre = np.array([100.0, 60.0]), np.array([0, 0])
    choix, pressions = placer_stations(besoin, offre, np.eye(2, dtype=bool), np.ones(2), 3)
    assert choix == [0, 1, 0]
    assert pressions == [50.0, 30.0, 25.0]


def test_facteur_saturation_borne():
    assert facteur_saturation(pd.Series([0.0, 0.2, 1.0])).tolist() == [0.75, 0.75, 1.25]


def test_recouvrement():
    a = pd.DataFrame({"z": ["x", "y"], "points_recommandes": [4, 6]})
    b = pd.DataFrame({"z": ["x", "w"], "points_recommandes": [2, 8]})
    assert recouvrement(a, b, "z") == pytest.approx(0.2)


def test_etat_reconstruit_a_partir_des_changements():
    t1, t2 = pd.Timestamp("2026-12-20 06:00", tz="UTC"), pd.Timestamp("2026-12-20 12:00", tz="UTC")
    jour = pd.DataFrame(
        [
            (t1, "p1", "en_service", "libre", t1),
            (t1, "p2", "en_service", "occupe", t1),
            (t1, "p3", "hors_service", "libre", t1),
            (t2, "p1", "en_service", "occupe", t2),
        ],
        columns=[
            "horodatage_collecte",
            "id_pdc_itinerance",
            "etat_pdc",
            "occupation_pdc",
            "horodatage",
        ],
    )
    obs = [observations_utiles(etat, instant) for instant, etat in etats_par_passage(jour)]
    assert obs[0].to_dict() == {"p1": 0, "p2": 1}  # p3 est hors service
    assert obs[1].to_dict() == {"p1": 1, "p2": 1}  # p2 garde son dernier état connu
