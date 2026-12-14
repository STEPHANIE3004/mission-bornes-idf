"""Garde-fou avant l'envoi de la branche donnees-collecte.

La branche n'a qu'un commit sans historique : un envoi fautif effacerait les données.
On compare donc le contenu actuellement sur GitHub (AVANT) à celui qu'on va envoyer
(APRES) et on refuse l'envoi si :
- un fichier présent avant a disparu ;
- un fichier journalier de collecte a perdu des lignes ;
- le nombre total de lignes de collecte a baissé.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pyarrow.parquet as pq

DOSSIER_COLLECTE = "collecte"


def lister_fichiers(racine: Path) -> set[str]:
    """Chemins relatifs des fichiers, hors dossier .git."""
    if not racine.exists():
        return set()
    return {
        p.relative_to(racine).as_posix()
        for p in racine.rglob("*")
        if p.is_file() and ".git" not in p.relative_to(racine).parts
    }


def lignes_par_jour(racine: Path) -> dict[str, int]:
    """Nombre de lignes de chaque fichier de collecte (lu dans les métadonnées Parquet)."""
    dossier = racine / DOSSIER_COLLECTE
    if not dossier.exists():
        return {}
    return {p.name: pq.ParquetFile(p).metadata.num_rows for p in sorted(dossier.glob("*.parquet"))}


def verifier(avant: Path, apres: Path) -> list[str]:
    """Liste des problèmes trouvés (vide si l'envoi est sans risque)."""
    problemes = []

    for chemin in sorted(lister_fichiers(avant) - lister_fichiers(apres)):
        problemes.append(f"fichier disparu : {chemin}")

    lignes_avant, lignes_apres = lignes_par_jour(avant), lignes_par_jour(apres)
    for jour, n_avant in lignes_avant.items():
        n_apres = lignes_apres.get(jour)
        if n_apres is not None and n_apres < n_avant:
            problemes.append(f"lignes perdues dans {jour} : {n_avant} -> {n_apres}")

    total_avant, total_apres = sum(lignes_avant.values()), sum(lignes_apres.values())
    if total_apres < total_avant:
        problemes.append(f"total des lignes en baisse : {total_avant} -> {total_apres}")
    return problemes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--avant", type=Path, required=True, help="Contenu actuel sur GitHub")
    parser.add_argument("--apres", type=Path, required=True, help="Contenu à envoyer")
    args = parser.parse_args()

    problemes = verifier(args.avant, args.apres)
    lignes_avant = sum(lignes_par_jour(args.avant).values())
    lignes_apres = sum(lignes_par_jour(args.apres).values())
    jours = len(lignes_par_jour(args.apres))
    if problemes:
        print("ENVOI REFUSÉ, risque de perte de données :", file=sys.stderr)
        for probleme in problemes:
            print(f"  - {probleme}", file=sys.stderr)
        sys.exit(1)
    print(f"Vérification OK : {jours} jours, {lignes_avant} -> {lignes_apres} lignes de collecte.")


if __name__ == "__main__":
    main()
