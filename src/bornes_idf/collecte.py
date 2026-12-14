"""Collecteur des données dynamiques IRVE d'Île-de-France, lancé toutes les 30 minutes.

Chaque passage télécharge le fichier dynamique national (10 Mo), garde les points
présents dans la table de référence IDF, puis complète le fichier Parquet du jour :
photo complète au premier passage de la journée (date à Paris), ensuite seulement
les lignes dont etat_pdc, occupation_pdc ou horodatage ont changé.
"""

from __future__ import annotations

import argparse
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from bornes_idf import config
from bornes_idf.reference import date_reference, lire_reference
from bornes_idf.telechargement import lire_csv, telecharger

_DICO = pa.dictionary(pa.int8(), pa.string())
SCHEMA_PHOTO = pa.schema(
    [
        ("horodatage_collecte", pa.timestamp("ms", tz="UTC")),  # Parquet ne stocke pas les secondes
        ("type_ligne", _DICO),
        ("id_pdc_itinerance", pa.string()),
        ("etat_pdc", _DICO),
        ("occupation_pdc", _DICO),
        ("horodatage", pa.timestamp("ms", tz="UTC")),
    ]
)
COMPRESSION = "zstd"
NIVEAU_COMPRESSION = 9


# --- Préparation du fichier dynamique -------------------------------------------------


def convertir_horodatages(valeurs: pd.Series) -> pd.Series:
    """Convertit les 4 formats rencontrés en UTC. Sans fuseau : supposé UTC."""
    dates = pd.to_datetime(valeurs, utc=True, format="mixed", errors="coerce")
    return dates.astype("datetime64[ms, UTC]")


def normaliser_dynamique(brut: pd.DataFrame) -> pd.DataFrame:
    """Nettoie le fichier dynamique et garde le relevé le plus récent de chaque point."""
    df = brut[config.COLONNES_DYNAMIQUE].copy()
    df["id_pdc_itinerance"] = df["id_pdc_itinerance"].str.strip()
    for colonne in ("etat_pdc", "occupation_pdc"):
        df[colonne] = df[colonne].str.strip().str.lower()
    df["horodatage"] = convertir_horodatages(df["horodatage"])
    df = df.dropna(subset=["id_pdc_itinerance"])
    df = df.sort_values("horodatage", na_position="first", kind="stable")
    return df.drop_duplicates("id_pdc_itinerance", keep="last").reset_index(drop=True)


def filtrer_idf(dynamique: pd.DataFrame, reference: pd.DataFrame) -> pd.DataFrame:
    """Garde les points du dynamique présents dans la référence IDF."""
    garde = dynamique["id_pdc_itinerance"].isin(reference["id_pdc_itinerance"])
    return dynamique[garde].reset_index(drop=True)


def est_actif(horodatage: pd.Series, instant: datetime) -> pd.Series:
    """Actif : horodatage changé dans les dernières 24 h avant l'instant de collecte.

    Si la valeur actuelle date de moins de 24 h, c'est qu'elle a été modifiée dans
    cette fenêtre. Un horodatage trop en avance sur l'instant est jugé faux.
    """
    debut = pd.Timestamp(instant) - pd.Timedelta(hours=config.FENETRE_ACTIVITE_HEURES)
    fin = pd.Timestamp(instant) + pd.Timedelta(hours=config.TOLERANCE_FUTUR_HEURES)
    return horodatage.between(debut, fin).fillna(False).astype(bool)


# --- Photos journalières -------------------------------------------------------------


def chemin_du_jour(dossier: Path, instant: datetime) -> Path:
    jour = pd.Timestamp(instant).tz_convert(config.FUSEAU_JOURNEE).date()
    return dossier / f"{jour.isoformat()}.parquet"


def etat_precedent(photo_du_jour: pd.DataFrame) -> pd.DataFrame:
    """Dernier état connu de chaque point, en rejouant la photo complète puis les changements."""
    trie = photo_du_jour.sort_values("horodatage_collecte", kind="stable")
    return trie.drop_duplicates("id_pdc_itinerance", keep="last")


def _egales(a: pd.Series, b: pd.Series) -> pd.Series:
    if not pd.api.types.is_datetime64_any_dtype(a):
        a, b = a.astype(object), b.astype(object)
    egal = (a == b).fillna(False).astype(bool)
    return egal | (a.isna() & b.isna())


def selectionner_changements(courant: pd.DataFrame, precedent: pd.DataFrame) -> pd.DataFrame:
    """Lignes nouvelles ou dont une colonne suivie a changé depuis le passage précédent."""
    fusion = courant.merge(
        precedent[["id_pdc_itinerance", *config.COLONNES_SUIVIES]],
        on="id_pdc_itinerance",
        how="left",
        suffixes=("", "_prec"),
        indicator=True,
    )
    change = fusion["_merge"].eq("left_only")
    for colonne in config.COLONNES_SUIVIES:
        change |= ~_egales(fusion[colonne], fusion[f"{colonne}_prec"])
    return courant[change.to_numpy()]


def vers_table(photo: pd.DataFrame) -> pa.Table:
    """DataFrame vers table Arrow au schéma fixe des photos."""
    colonnes = []
    for champ in SCHEMA_PHOTO:
        valeurs = photo[champ.name]
        if pa.types.is_dictionary(champ.type):
            tableau = pa.array(valeurs.astype(object), type=pa.string(), from_pandas=True)
            colonnes.append(tableau.dictionary_encode().cast(champ.type))
        elif pa.types.is_timestamp(champ.type):
            unite = f"datetime64[{champ.type.unit}, UTC]"
            colonnes.append(pa.array(valeurs.astype(unite), type=champ.type, from_pandas=True))
        else:
            colonnes.append(pa.array(valeurs.astype(object), type=champ.type, from_pandas=True))
    return pa.Table.from_arrays(colonnes, schema=SCHEMA_PHOTO)


def ecrire_photo(photo: pd.DataFrame, chemin: Path) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    temporaire = chemin.with_suffix(".tmp")
    pq.write_table(
        vers_table(photo),
        temporaire,
        compression=COMPRESSION,
        compression_level=NIVEAU_COMPRESSION,
    )
    os.replace(temporaire, chemin)


def ajouter_passage(
    dossier: Path, courant: pd.DataFrame, instant: datetime
) -> tuple[Path, int, str]:
    """Complète le fichier du jour avec ce passage. Renvoie (fichier, lignes ajoutées, type)."""
    chemin = chemin_du_jour(dossier, instant)
    if chemin.exists():
        existant = pd.read_parquet(chemin)
        nouvelles = selectionner_changements(courant, etat_precedent(existant))
        type_ligne = config.TYPE_CHANGEMENT
    else:
        existant, nouvelles, type_ligne = None, courant, config.TYPE_COMPLETE

    nouvelles = nouvelles.assign(
        horodatage_collecte=pd.Timestamp(instant).floor("s"), type_ligne=type_ligne
    )[config.COLONNES_PHOTO]
    nouvelles = nouvelles.sort_values("id_pdc_itinerance")

    if existant is not None and nouvelles.empty:
        return chemin, 0, type_ligne
    photo = nouvelles if existant is None else pd.concat([existant, nouvelles], ignore_index=True)
    ecrire_photo(photo, chemin)
    return chemin, len(nouvelles), type_ligne


# --- Point d'entrée ------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reference", type=Path, required=True, help="Référence IDF (Parquet)")
    parser.add_argument("--dossier", type=Path, required=True, help="Dossier des photos du jour")
    parser.add_argument("--dynamique", type=Path, help="CSV dynamique local (sinon téléchargé)")
    args = parser.parse_args()

    instant = datetime.now(UTC)
    reference = lire_reference(args.reference)
    genere_le = date_reference(args.reference)
    if genere_le is None or instant - genere_le > timedelta(days=2):
        print(f"Attention : référence ancienne ou non datée (générée le {genere_le}).")

    source = args.dynamique if args.dynamique else telecharger(config.URL_DYNAMIQUE)
    dynamique = normaliser_dynamique(lire_csv(source, config.COLONNES_DYNAMIQUE))
    idf = filtrer_idf(dynamique, reference)
    chemin, lignes, type_ligne = ajouter_passage(args.dossier, idf, instant)

    actifs = int(est_actif(idf["horodatage"], instant).sum())
    print(
        f"{instant:%Y-%m-%d %H:%M} UTC : {len(dynamique)} points au national, "
        f"{len(idf)} en IDF dont {actifs} actifs ; "
        f"{lignes} lignes « {type_ligne} » ajoutées à {chemin.name} "
        f"({chemin.stat().st_size / 1024:.0f} Ko)"
    )


if __name__ == "__main__":
    main()
