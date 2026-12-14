"""Couverture des données dynamiques en Île-de-France, par département, à trois niveaux.

1. points du fichier statique (référence IDF) ;
2. points présents dans le fichier dynamique ;
3. points actifs (horodatage changé dans les 24 h avant le relevé).
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from bornes_idf import config
from bornes_idf.collecte import est_actif, filtrer_idf, normaliser_dynamique
from bornes_idf.reference import construire_reference
from bornes_idf.telechargement import lire_csv


def mesurer_couverture(
    reference: pd.DataFrame, dynamique: pd.DataFrame, instant: datetime
) -> pd.DataFrame:
    """Tableau par département (plus une ligne Île-de-France) des trois niveaux."""
    idf = filtrer_idf(dynamique, reference).merge(
        reference[["id_pdc_itinerance", "departement"]], on="id_pdc_itinerance"
    )
    idf["actif"] = est_actif(idf["horodatage"], instant)

    tableau = pd.DataFrame(
        {
            "statique": reference.groupby("departement").size(),
            "dynamique": idf.groupby("departement").size(),
            "actifs": idf.groupby("departement")["actif"].sum(),
        }
    ).reindex(list(config.DEPARTEMENTS_IDF))
    tableau = tableau.fillna(0).astype(int)
    tableau.loc["IDF"] = tableau.sum()
    tableau["part_dynamique"] = tableau["dynamique"] / tableau["statique"]
    tableau["part_actifs"] = tableau["actifs"] / tableau["statique"]
    tableau["actifs_sur_dynamique"] = tableau["actifs"] / tableau["dynamique"]
    tableau.insert(
        0, "nom", [config.NOMS_DEPARTEMENTS.get(d, "Île-de-France") for d in tableau.index]
    )
    tableau.index.name = "departement"
    return tableau


def nombre(n: int) -> str:
    """Nombre avec une espace comme séparateur de milliers."""
    return f"{int(n):_}".replace("_", " ")


def en_markdown(tableau: pd.DataFrame) -> str:
    entete = (
        "| Dép. | Nom | Points statique | Dans le dynamique | % | Actifs 24 h | % du statique "
        "| % du dynamique |\n|---|---|---:|---:|---:|---:|---:|---:|\n"
    )
    lignes = []
    for dep, l in tableau.iterrows():
        gras = "**" if dep == "IDF" else ""
        lignes.append(
            f"| {gras}{dep}{gras} | {gras}{l['nom']}{gras} | {nombre(l['statique'])} "
            f"| {nombre(l['dynamique'])} | {l['part_dynamique']:.0%} | {nombre(l['actifs'])} "
            f"| {l['part_actifs']:.0%} | {l['actifs_sur_dynamique']:.0%} |"
        )
    return entete + "\n".join(lignes) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--statique", type=Path, required=True, help="CSV statique local")
    parser.add_argument("--dynamique", type=Path, required=True, help="CSV dynamique local")
    parser.add_argument(
        "--instant",
        help="Instant du relevé dynamique, ISO 8601 (défaut : date de modification du fichier)",
    )
    parser.add_argument("--sortie", type=Path, help="Fichier Markdown où écrire le tableau")
    args = parser.parse_args()

    instant = (
        datetime.fromisoformat(args.instant)
        if args.instant
        else datetime.fromtimestamp(args.dynamique.stat().st_mtime, tz=UTC)
    )
    statique = lire_csv(args.statique, config.COLONNES_STATIQUE)
    reference = construire_reference(statique)
    dynamique = normaliser_dynamique(lire_csv(args.dynamique, config.COLONNES_DYNAMIQUE))
    tableau = mesurer_couverture(reference, dynamique, instant)

    hors_statique = (~dynamique["id_pdc_itinerance"].isin(statique["id_pdc_itinerance"])).sum()
    sources = reference["source_departement"].value_counts()
    texte = (
        f"Relevé dynamique du {instant:%Y-%m-%d %H:%M} UTC.\n\n"
        + en_markdown(tableau)
        + f"\nDépartement trouvé par le code INSEE pour {nombre(sources.get('insee', 0))} points, "
        f"par le code postal pour {nombre(sources.get('code_postal', 0))}.\n"
        f"Au national, {nombre(hors_statique)} points du dynamique (sur {nombre(len(dynamique))}) "
        "sont absents du statique : impossible de les situer.\n"
    )
    print(texte)
    if args.sortie:
        args.sortie.write_text(texte, encoding="utf-8")


if __name__ == "__main__":
    main()
