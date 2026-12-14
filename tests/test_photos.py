"""Tests du format des photos journalières (Parquet compressé, complète puis changements)."""

from datetime import UTC, datetime, timedelta

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from bornes_idf import config
from bornes_idf.collecte import SCHEMA_PHOTO, ajouter_passage, chemin_du_jour

T0 = datetime(2026, 12, 14, 8, 0, tzinfo=UTC)


def etat(lignes):
    df = pd.DataFrame(lignes, columns=config.COLONNES_DYNAMIQUE)
    df["horodatage"] = pd.to_datetime(df["horodatage"], utc=True).astype("datetime64[ms, UTC]")
    return df


def premier_etat():
    return etat(
        [
            ["A", "en_service", "libre", "2026-12-14 07:00"],
            ["B", "en_service", "occupe", "2026-12-14 07:10"],
            ["C", "hors_service", "inconnu", "2026-12-01 00:00"],
        ]
    )


def test_premier_passage_photo_complete(tmp_path):
    chemin, lignes, type_ligne = ajouter_passage(tmp_path, premier_etat(), T0)
    assert chemin.name == "2026-12-14.parquet"
    assert (lignes, type_ligne) == (3, config.TYPE_COMPLETE)
    assert set(pd.read_parquet(chemin)["type_ligne"]) == {config.TYPE_COMPLETE}


def test_format_parquet_schema_et_compression(tmp_path):
    chemin, _, _ = ajouter_passage(tmp_path, premier_etat(), T0)
    fichier = pq.ParquetFile(chemin)
    assert fichier.schema_arrow.remove_metadata().equals(SCHEMA_PHOTO)
    assert fichier.schema_arrow.names == config.COLONNES_PHOTO
    assert fichier.metadata.row_group(0).column(0).compression == "ZSTD"
    photo = pd.read_parquet(chemin)
    assert str(photo["horodatage"].dtype) == "datetime64[ms, UTC]"
    assert (photo["horodatage_collecte"] == pd.Timestamp(T0)).all()


def test_passages_suivants_seulement_les_changements(tmp_path):
    ajouter_passage(tmp_path, premier_etat(), T0)

    # Rien ne change : aucune ligne ajoutée
    _, lignes, type_ligne = ajouter_passage(tmp_path, premier_etat(), T0 + timedelta(minutes=30))
    assert (lignes, type_ligne) == (0, config.TYPE_CHANGEMENT)

    # A change d'occupation, B seulement d'horodatage, D apparaît, C ne bouge pas
    deuxieme = etat(
        [
            ["A", "en_service", "occupe", "2026-12-14 07:00"],
            ["B", "en_service", "occupe", "2026-12-14 08:40"],
            ["C", "hors_service", "inconnu", "2026-12-01 00:00"],
            ["D", "en_service", "libre", "2026-12-14 08:45"],
        ]
    )
    chemin, lignes, _ = ajouter_passage(tmp_path, deuxieme, T0 + timedelta(hours=1))
    assert lignes == 3
    photo = pd.read_parquet(chemin)
    changements = photo[photo["type_ligne"] == config.TYPE_CHANGEMENT]
    assert sorted(changements["id_pdc_itinerance"]) == ["A", "B", "D"]
    assert len(photo) == 6

    # Comparaison avec l'état reconstruit (complète + changements), pas avec la photo complète
    _, lignes, _ = ajouter_passage(tmp_path, deuxieme, T0 + timedelta(minutes=90))
    assert lignes == 0


def test_valeurs_manquantes_ne_creent_pas_de_faux_changements(tmp_path):
    avec_manques = etat([["A", None, "libre", None]])
    ajouter_passage(tmp_path, avec_manques, T0)
    _, lignes, _ = ajouter_passage(tmp_path, avec_manques, T0 + timedelta(minutes=30))
    assert lignes == 0


def test_un_fichier_par_jour_a_l_heure_de_paris(tmp_path):
    # 23:30 UTC le 14/12 = 00:30 à Paris le 15/12 : nouveau fichier, photo complète
    assert chemin_du_jour(tmp_path, T0).name == "2026-12-14.parquet"
    soir = datetime(2026, 12, 14, 23, 30, tzinfo=UTC)
    ajouter_passage(tmp_path, premier_etat(), T0)
    chemin, lignes, type_ligne = ajouter_passage(tmp_path, premier_etat(), soir)
    assert chemin.name == "2026-12-15.parquet"
    assert (lignes, type_ligne) == (3, config.TYPE_COMPLETE)
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "2026-12-14.parquet",
        "2026-12-15.parquet",
    ]


def test_colonnes_categorielles_en_dictionnaire(tmp_path):
    chemin, _, _ = ajouter_passage(tmp_path, premier_etat(), T0)
    schema = pq.read_schema(chemin)
    for nom in ("type_ligne", "etat_pdc", "occupation_pdc"):
        assert pa.types.is_dictionary(schema.field(nom).type)
