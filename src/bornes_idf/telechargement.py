"""Téléchargement et lecture des fichiers CSV IRVE."""

from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
import requests

DELAI_SECONDES = 120


def telecharger(url: str) -> bytes:
    """Télécharge un fichier entier (le serveur ignore les requêtes partielles)."""
    reponse = requests.get(url, timeout=DELAI_SECONDES)
    reponse.raise_for_status()
    return reponse.content


def lire_csv(source: str | Path | bytes, colonnes: list[str]) -> pd.DataFrame:
    """Lit un CSV IRVE en texte brut, en ne gardant que les colonnes demandées.

    Quelques lignes du fichier statique sont mal encodées : on remplace les octets
    invalides au lieu d'échouer, les colonnes utiles ne sont pas concernées.
    """
    if isinstance(source, bytes):
        source = io.BytesIO(source)
    return pd.read_csv(
        source,
        dtype=str,
        usecols=lambda c: c in colonnes,
        encoding="utf-8",
        encoding_errors="replace",
        low_memory=False,
    )
