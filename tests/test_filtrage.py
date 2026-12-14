"""Tests du filtrage Île-de-France : département, référence, jointure avec le dynamique."""

from datetime import UTC, datetime

import pandas as pd
import pytest

from bornes_idf.collecte import est_actif, filtrer_idf, normaliser_dynamique
from bornes_idf.reference import (
    code_postal_depuis_adresse,
    construire_reference,
    date_reference,
    ecrire_reference,
    lire_reference,
    normaliser_insee,
)


def statique(lignes):
    colonnes = [
        "id_pdc_itinerance",
        "code_insee_commune",
        "adresse_station",
        "puissance_nominale",
        "consolidated_longitude",
        "consolidated_latitude",
        "consolidated_is_lon_lat_correct",
        "date_maj",
    ]
    return pd.DataFrame(lignes, columns=colonnes, dtype="str")


@pytest.fixture
def exemple_statique():
    return statique(
        [
            ["FRA1", "75115", "1 rue X 75015 Paris", "22", "2.29", "48.84", "true", "2025-01-01"],
            [
                "FRA2",
                None,
                "3 av. Foch 92100 Boulogne",
                "7.4",
                "2.24",
                "48.83",
                "true",
                "2025-01-01",
            ],
            [
                "FRA3",
                "6161",
                "287 av. Bel Air 06270 Villeneuve",
                "7.4",
                "7.13",
                "43.6",
                "true",
                "2025-01-01",
            ],
            ["FRA4", None, "Parking du centre", "50", "2.5", "48.9", "false", "2025-01-01"],
            [
                "FRA5",
                "91228",
                "10000 route 95000 Cergy",
                "150",
                "2.4",
                "48.6",
                "true",
                "2025-01-01",
            ],
            ["FRA6", "2A004", "Ajaccio 20000", "22", "8.7", "41.9", "true", "2025-01-01"],
            ["FRA1", "75115", "1 rue X 75015 Paris", "50", "2.29", "48.84", "true", "2026-06-01"],
        ]
    )


def test_normaliser_insee_complete_le_zero_et_rejette_le_reste():
    codes = pd.Series(["6161", "75115", " 2a004 ", "abc", None, "123456"], dtype="str")
    assert normaliser_insee(codes).tolist()[:3] == ["06161", "75115", "2A004"]
    assert normaliser_insee(codes).isna().tolist()[3:] == [True, True, True]


def test_code_postal_prend_le_dernier_groupe_de_cinq_chiffres():
    adresses = pd.Series(["10000 route 95000 Cergy", "Parking", None], dtype="str")
    resultat = code_postal_depuis_adresse(adresses)
    assert resultat[0] == "95000" and resultat[1:].isna().all()


def test_reference_garde_seulement_l_ile_de_france(exemple_statique):
    ref = construire_reference(exemple_statique)
    assert sorted(ref["id_pdc_itinerance"]) == ["FRA1", "FRA2", "FRA5"]
    assert set(ref["departement"]) <= {"75", "77", "78", "91", "92", "93", "94", "95"}


def test_insee_prioritaire_puis_code_postal_pour_le_departement(exemple_statique):
    ref = construire_reference(exemple_statique).set_index("id_pdc_itinerance")
    # INSEE 91228 prime sur le code postal 95000 de l'adresse
    assert ref.loc["FRA5", ["departement", "source_departement"]].tolist() == ["91", "insee"]
    # Sans INSEE : département par le code postal, mais pas de code commune
    assert ref.loc["FRA2", ["departement", "source_departement"]].tolist() == ["92", "code_postal"]
    assert pd.isna(ref.loc["FRA2", "code_commune"])
    assert ref.loc["FRA1", "code_commune"] == "75115"


def test_reference_un_point_par_identifiant_le_plus_recent(exemple_statique):
    ref = construire_reference(exemple_statique)
    assert ref["id_pdc_itinerance"].is_unique
    assert ref.set_index("id_pdc_itinerance").loc["FRA1", "puissance_kw"] == 50.0


def test_reference_relue_avec_sa_date(exemple_statique, tmp_path):
    ref = construire_reference(exemple_statique)
    quand = datetime(2026, 12, 14, 3, 17, tzinfo=UTC)
    ecrire_reference(ref, tmp_path / "ref.parquet", genere_le=quand)
    relue = lire_reference(tmp_path / "ref.parquet")
    assert relue.columns.tolist() == ref.columns.tolist() and len(relue) == 3
    assert date_reference(tmp_path / "ref.parquet") == quand


def dynamique(lignes):
    return pd.DataFrame(
        lignes,
        columns=["id_pdc_itinerance", "etat_pdc", "occupation_pdc", "horodatage"],
        dtype="str",
    )


def test_horodatages_de_formats_differents_convertis_en_utc():
    dyn = normaliser_dynamique(
        dynamique(
            [
                ["A", "en_service", "libre", "2026-12-14T05:50:00+01:00"],
                ["B", "en_service", "libre", "2026-12-09 10:12:44+00:00"],
                ["C", "en_service", "libre", "2026-12-09T10:12:44Z"],
                ["D", "en_service", "libre", "2016-04-14 13:27:31"],
                ["E", "en_service", "libre", "pas une date"],
            ]
        )
    ).set_index("id_pdc_itinerance")
    assert dyn.loc["A", "horodatage"] == pd.Timestamp("2026-12-14 04:50", tz="UTC")
    assert dyn.loc["B", "horodatage"] == dyn.loc["C", "horodatage"]
    assert dyn.loc["D", "horodatage"] == pd.Timestamp("2016-04-14 13:27:31", tz="UTC")
    assert pd.isna(dyn.loc["E", "horodatage"])


def test_dynamique_garde_le_releve_le_plus_recent():
    dyn = normaliser_dynamique(
        dynamique(
            [
                ["A", "en_service", "occupe", "2026-12-14 08:00:00+00:00"],
                ["A", "hors_service", "inconnu", "2026-12-13 08:00:00+00:00"],
                ["A", "en_service", "libre", None],
            ]
        )
    )
    assert len(dyn) == 1 and dyn.loc[0, "occupation_pdc"] == "occupe"


def test_filtrer_idf_par_la_reference(exemple_statique):
    ref = construire_reference(exemple_statique)
    dyn = normaliser_dynamique(
        dynamique(
            [
                ["FRA1", "en_service", "libre", "2026-12-14 08:00:00+00:00"],
                ["FRA3", "en_service", "libre", "2026-12-14 08:00:00+00:00"],
                ["INCONNU", "en_service", "libre", "2026-12-14 08:00:00+00:00"],
            ]
        )
    )
    assert filtrer_idf(dyn, ref)["id_pdc_itinerance"].tolist() == ["FRA1"]


def test_actif_si_horodatage_dans_les_24_dernieres_heures():
    instant = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    horodatages = pd.Series(
        pd.to_datetime(
            [
                "2026-12-14 11:00",  # 1 h avant : actif
                "2026-12-13 12:00",  # pile 24 h : actif
                "2026-12-13 11:59",  # plus de 24 h : inactif
                "2026-12-14 12:30",  # léger décalage d'horloge : actif
                "2026-12-14 15:00",  # 3 h dans le futur : faux, inactif
                None,
            ],
            utc=True,
        )
    )
    assert est_actif(horodatages, instant).tolist() == [True, True, False, True, False, False]
