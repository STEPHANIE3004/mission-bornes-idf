"""Table de référence des points de charge d'Île-de-France, tirée du fichier statique.

Lancée une fois par jour. Le collecteur des 30 minutes s'en sert pour filtrer
le fichier dynamique sans retélécharger les 131 Mo du statique.

Département : code INSEE de la commune, sinon code postal trouvé dans l'adresse.
Commune : uniquement le code INSEE déclaré (le code postal n'est pas un code commune).
"""

from __future__ import annotations

import argparse
import os
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from bornes_idf import config
from bornes_idf.telechargement import lire_csv, telecharger

MOTIF_INSEE = r"^(\d{5}|2[AB]\d{3})$"
MOTIF_CODE_POSTAL = r"\b(\d{5})\b"
CLE_DATE = b"bornes_idf.genere_le"


def normaliser_insee(codes: pd.Series) -> pd.Series:
    """Remet en forme un code INSEE (zéro initial perdu, espaces) ; NaN si invalide."""
    propre = codes.astype("str").str.strip().str.upper()
    propre = propre.where(~propre.str.fullmatch(r"\d{4}", na=False), "0" + propre)
    return propre.where(propre.str.fullmatch(MOTIF_INSEE, na=False))


def departement_depuis_insee(insee: pd.Series) -> pd.Series:
    """Département d'un code INSEE valide (3 caractères pour l'outre-mer)."""
    outre_mer = insee.str.startswith("97", na=False)
    return insee.str[:2].where(~outre_mer, insee.str[:3])


def code_postal_depuis_adresse(adresses: pd.Series) -> pd.Series:
    """Dernier groupe de 5 chiffres de l'adresse (le code postal est avant la ville)."""
    trouves = adresses.astype("str").str.findall(MOTIF_CODE_POSTAL)
    return trouves.map(lambda liste: liste[-1] if isinstance(liste, list) and liste else None)


def ajouter_departement(statique: pd.DataFrame) -> pd.DataFrame:
    """Ajoute departement, source_departement et code_commune."""
    df = statique.copy()
    insee = normaliser_insee(df["code_insee_commune"])
    dep_insee = departement_depuis_insee(insee)
    dep_postal = code_postal_depuis_adresse(df["adresse_station"]).str[:2]

    df["code_commune"] = insee
    df["departement"] = dep_insee.fillna(dep_postal)
    df["source_departement"] = pd.Series(pd.NA, index=df.index, dtype="str")
    df.loc[dep_insee.notna(), "source_departement"] = "insee"
    df.loc[dep_insee.isna() & dep_postal.notna(), "source_departement"] = "code_postal"
    return df


def construire_reference(statique: pd.DataFrame) -> pd.DataFrame:
    """Garde les points d'Île-de-France avec les colonnes utiles, un point par ligne."""
    df = ajouter_departement(statique)
    df = df[df["departement"].isin(config.DEPARTEMENTS_IDF)]

    # Le statique est déjà dédoublonné, il reste de rares doublons : on garde le plus récent.
    df = df.sort_values("date_maj", na_position="first").drop_duplicates(
        "id_pdc_itinerance", keep="last"
    )

    reference = pd.DataFrame(
        {
            "id_pdc_itinerance": df["id_pdc_itinerance"].str.strip(),
            "departement": df["departement"],
            "source_departement": df["source_departement"],
            "code_commune": df["code_commune"],
            "puissance_kw": pd.to_numeric(df["puissance_nominale"], errors="coerce"),
            "longitude": pd.to_numeric(df["consolidated_longitude"], errors="coerce"),
            "latitude": pd.to_numeric(df["consolidated_latitude"], errors="coerce"),
            "coordonnees_fiables": df["consolidated_is_lon_lat_correct"].str.lower().eq("true"),
        }
    )
    return reference.sort_values("id_pdc_itinerance").reset_index(drop=True)[
        config.COLONNES_REFERENCE
    ]


def ecrire_reference(
    reference: pd.DataFrame, chemin: Path, genere_le: datetime | None = None
) -> None:
    """Écrit la référence en Parquet, avec sa date de génération dans les métadonnées."""
    genere_le = genere_le or datetime.now(UTC)
    table = pa.Table.from_pandas(reference, preserve_index=False)
    metadonnees = {**(table.schema.metadata or {}), CLE_DATE: genere_le.isoformat().encode()}
    chemin.parent.mkdir(parents=True, exist_ok=True)
    temporaire = chemin.with_suffix(".tmp")
    pq.write_table(table.replace_schema_metadata(metadonnees), temporaire, compression="zstd")
    os.replace(temporaire, chemin)


def lire_reference(chemin: Path) -> pd.DataFrame:
    return pd.read_parquet(chemin)


def date_reference(chemin: Path) -> datetime | None:
    """Date de génération inscrite dans le fichier (None si absente)."""
    valeur = (pq.read_schema(chemin).metadata or {}).get(CLE_DATE)
    return datetime.fromisoformat(valeur.decode()) if valeur else None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sortie", type=Path, required=True, help="Fichier Parquet produit")
    parser.add_argument("--statique", type=Path, help="CSV statique local (sinon téléchargé)")
    args = parser.parse_args()

    source = args.statique if args.statique else telecharger(config.URL_STATIQUE)
    reference = construire_reference(lire_csv(source, config.COLONNES_STATIQUE))
    ecrire_reference(reference, args.sortie)
    print(f"Référence IDF : {len(reference)} points de charge écrits dans {args.sortie}")
    print(reference["departement"].value_counts().sort_index().to_string())


if __name__ == "__main__":
    main()
