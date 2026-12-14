"""Tests des contrôles de l'audit qualité."""

import pandas as pd

from bornes_idf.audit import (
    audit_ore,
    comparer_ore_sdes,
    indicateurs_insee,
    statut_localisation,
)


def s(valeurs):
    return pd.Series(valeurs, dtype="str")


def test_vote_des_trois_indices_de_departement():
    statut = statut_localisation(
        dep_insee=s(["75", None, "01", "93", "77", "92", None, "78"]),
        dep_postal=s(["75", None, "01", "53", "77", None, "92", "78"]),
        dep_gps=s(["75", "92", "78", "53", "94", "93", "92", None]),
    )
    assert statut.tolist() == [
        "coherent",  # trois indices d'accord
        "gps_seul",  # aucun indice déclaré
        "gps_contredit",  # INSEE et code postal disent 01, le GPS dit 78 : GPS faux
        "gps_confirme",  # INSEE faux (93), le code postal confirme le GPS (53)
        "gps_contredit",  # 77 et 77 contre 94
        "ambigu",  # un seul indice (INSEE 92) contre le GPS 93
        "coherent",  # un seul indice, d'accord avec le GPS
        "sans_gps",
    ]


def ore(lignes):
    return pd.DataFrame(
        lignes,
        columns=[
            "codgeo",
            "libgeo",
            "date_arrete",
            "nb_vp",
            "nb_vp_rechargeables_el",
            "nb_vp_rechargeables_gaz",
        ],
    ).astype({"codgeo": "str", "date_arrete": "str"})


def par_probleme(constats):
    return {c.probleme.split(" :")[0].split(" (")[0]: c.lignes for c in constats}


def test_audit_ore_codes_fictifs_anciens_et_sauts():
    df = ore(
        [
            ["75101", "PARIS 1", "2024-09-30", 1000, 100, 0],
            ["75101", "PARIS 1", "2024-12-31", 1000, 200, 0],  # +100 % sur une base de 100 : saut
            ["93059", "PIERREFITTE", "2024-12-31", 500, 10, 0],  # ancienne commune
            ["75999", "FORAINS", "2024-12-31", 50, 0, 0],  # code fictif
            ["77001", "PETITE", "2024-12-31", 3, 2, 0],  # petites valeurs
        ]
    )
    resultats = par_probleme(audit_ore(df, communes_2026={"75101", "77001"}))
    assert resultats["Codes fictifs NON IDENTIFIE"] == 1
    assert resultats["Ancienne commune"] == 1
    assert resultats["Communes de moins de 5 voitures au total"] == 1
    assert resultats["Valeurs de 1 à 4 voitures électriques"] == 1
    assert resultats["Voitures électriques plus nombreuses que les voitures"] == 0
    assert resultats["Saut trimestriel de plus de 50%"] == 1


def test_comparaison_ore_sdes_detecte_les_hybrides():
    df = ore([["75101", "A", "2024-12-31", 1000, 20, 0], ["77001", "B", "2024-12-31", 800, 40, 0]])
    sdes = pd.DataFrame(
        {
            "geocode_commune": ["75101", "75101", "75101", "77001", "77001", "77001"],
            "annee": [2025] * 6,
            "carburant": ["Électrique", "Hybride rechargeable", "Essence - thermique"] * 2,
            "numerateur": [10, 10, 480, 20, 20, 360],
        }
    )
    c = comparer_ore_sdes(df, sdes)
    assert c["rapport_median_ore_sur_rechargeables"] == 1.0
    assert c["rapport_median_ore_sur_electrique"] == 2.0
    assert c["rapport_median_parc_ore_sur_sdes"] == 2.0


def test_indicateurs_insee_prend_les_totaux_des_autres_dimensions():
    dims = ["L_STAY", "TDW", "NRG_SRC", "CARS", "CARPARK", "NOR", "TSH", "BUILD_END", "UFS"]

    def ligne(valeur, **filtre):
        base = {d: "_T" for d in dims}
        base.update(filtre)
        return {
            "GEO": "751010101",
            "GEO_OBJECT": "IRIS",
            "TYP_IRIS": "H",
            "LAB_IRIS": "1",
            "OCS": "DW_MAIN",
            "RP_MEASURE": "DWELLINGS",
            "valeur": valeur,
            **base,
        }

    insee = pd.DataFrame(
        [
            ligne(100.0),
            ligne(30.0, CARPARK="1"),
            ligne(60.0, CARS="C_GE1"),
            ligne(10.0, TDW="1"),
            ligne(90.0, TDW="2"),
            ligne(50.0, TDW="2", TSH="100"),  # croisement : ne doit pas être compté
        ]
    )
    t = indicateurs_insee(insee).iloc[0]
    assert (t["rp"], t["rp_garl"], t["rp_voit1p"], t["rp_maison"], t["rp_appart"]) == (
        100,
        30,
        60,
        10,
        90,
    )
