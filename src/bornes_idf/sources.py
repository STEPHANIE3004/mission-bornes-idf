"""Téléchargement des sources de la phase 1, limitées à l'Île-de-France.

Chaque source est filtrée pendant le téléchargement (API ou lecture en flux) :
seule la partie Île-de-France est écrite sur le disque, au format Parquet.

    python -m bornes_idf.sources --dossier data/brut
"""

from __future__ import annotations

import argparse
import gzip
import io
import json
import tempfile
import zipfile
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests

from bornes_idf.config import DEPARTEMENTS_IDF

DELAI = 300
TAILLE_BLOC = 1 << 20

URL_ORE = (
    "https://opendata.agenceore.fr/data-fair/api/v1/datasets/voitures-par-commune-par-energie/lines"
)
URL_INSEE = "https://api.insee.fr/melodi/file/DS_RP_LOGEMENT_PRINC_IRIS/DS_RP_LOGEMENT_PRINC_IRIS_2023_CSV_FR"
URL_IGN = "https://data.geopf.fr/wfs/ows"
COUCHE_IGN = "STATISTICALUNITS.IRIS:contours_iris"  # moyenne échelle, édition 2026-01-01
URL_SDES = (
    "https://static.data.gouv.fr/resources/part-de-voitures-particulieres-vp-en-circulation-par-"
    "carburant/20261104-083044/part-de-voitures-particulieres-vp-en-circulation-par-carburant-"
    "commune.csv.gz"
)

FICHIERS = {
    "ore": "ore_voitures_idf.parquet",
    "insee": "insee_logement_iris_2023_idf.parquet",
    "ign": "ign_contours_iris_2026_idf.parquet",
    "sdes": "sdes_parc_vp_carburant_idf.parquet",
}


class Compteur:
    """Compte les octets réellement transférés, pour respecter la limite de disque."""

    def __init__(self) -> None:
        self.octets = 0

    def get(self, url: str, **kwargs) -> requests.Response:
        reponse = requests.get(url, timeout=DELAI, **kwargs)
        reponse.raise_for_status()
        if not kwargs.get("stream"):
            self.octets += len(reponse.content)
        return reponse

    def flux(self, url: str):
        """Itère sur les blocs d'un gros fichier sans le garder en mémoire."""
        with requests.get(url, timeout=DELAI, stream=True) as reponse:
            reponse.raise_for_status()
            for bloc in reponse.iter_content(TAILLE_BLOC):
                self.octets += len(bloc)
                yield bloc


def est_idf(codes: pd.Series) -> pd.Series:
    return codes.astype("str").str[:2].isin(DEPARTEMENTS_IDF)


# --- Agence ORE : filtre côté serveur ------------------------------------------------


def telecharger_ore(compteur: Compteur) -> pd.DataFrame:
    filtre = "codgeo:(" + " OR ".join(f"{d}*" for d in DEPARTEMENTS_IDF) + ")"
    parametres = {"qs": filtre, "size": 10000, "sort": "codgeo,date_arrete"}
    url, lignes = URL_ORE, []
    while url:
        page = compteur.get(url, params=parametres).json()
        lignes += page["results"]
        url, parametres = page.get("next"), None  # l'URL suivante contient déjà les paramètres
    df = pd.DataFrame(lignes).drop(columns=["_id", "_i", "_rand", "_score"], errors="ignore")
    return df.sort_values(["codgeo", "date_arrete"]).reset_index(drop=True)


# --- INSEE Melodi : zip national lu en flux, seules les lignes IDF sont gardées ------


def telecharger_insee(compteur: Compteur, archive: Path | None = None) -> pd.DataFrame:
    """Archive optionnelle : zip déjà téléchargé, pour ne pas le retélécharger."""
    with tempfile.TemporaryDirectory() as dossier:
        if archive is None or not archive.exists():
            archive = archive or Path(dossier) / "insee.zip"
            with archive.open("wb") as sortie:
                for bloc in compteur.flux(URL_INSEE):
                    sortie.write(bloc)
        with zipfile.ZipFile(archive) as zf:
            nom = next(
                n for n in zf.namelist() if n.lower().endswith(".csv") and "data" in n.lower()
            )
            morceaux = []
            with zf.open(nom) as f:
                for morceau in pd.read_csv(f, sep=";", dtype=str, chunksize=500_000):
                    code = morceau["GEO"].str.split("-").str[-1]
                    morceaux.append(morceau[est_idf(code)])
    df = pd.concat(morceaux, ignore_index=True)
    valeur = next(c for c in df.columns if c.startswith("OBS_VALUE"))
    df = df.rename(columns={valeur: "valeur"})
    df["valeur"] = pd.to_numeric(df["valeur"], errors="coerce")
    return df


# --- IGN : WFS filtré sur les 8 départements, en pages ------------------------------


def telecharger_ign(compteur: Compteur, taille_page: int = 2000) -> gpd.GeoDataFrame:
    filtre = " OR ".join(f"code_insee LIKE '{d}%'" for d in DEPARTEMENTS_IDF)
    pages, debut = [], 0
    while True:
        parametres = {
            "SERVICE": "WFS",
            "VERSION": "2.0.0",
            "REQUEST": "GetFeature",
            "TYPENAMES": COUCHE_IGN,
            "OUTPUTFORMAT": "application/json",
            "CQL_FILTER": filtre,
            "SORTBY": "cleabs",
            "COUNT": taille_page,
            "STARTINDEX": debut,
        }
        geojson = compteur.get(URL_IGN, params=parametres).json()
        if not geojson["features"]:
            break
        pages.append(gpd.GeoDataFrame.from_features(geojson["features"], crs="EPSG:4326"))
        debut += taille_page
        if len(geojson["features"]) < taille_page:
            break
    return pd.concat(pages, ignore_index=True).set_crs("EPSG:4326", allow_override=True)


# --- SDES : CSV gzip national lu en flux, IDF seulement ------------------------------


class _FluxFichier(io.RawIOBase):
    """Adapte un itérateur de blocs en fichier lisible (pour gzip)."""

    def __init__(self, blocs):
        self._blocs, self._reste = iter(blocs), b""

    def readable(self) -> bool:
        return True

    def readinto(self, tampon) -> int:
        while not self._reste:
            try:
                self._reste = next(self._blocs)
            except StopIteration:
                return 0
        n = min(len(tampon), len(self._reste))
        tampon[:n], self._reste = self._reste[:n], self._reste[n:]
        return n


def telecharger_sdes(compteur: Compteur) -> pd.DataFrame:
    flux = gzip.GzipFile(fileobj=io.BufferedReader(_FluxFichier(compteur.flux(URL_SDES))))
    morceaux = [
        m[est_idf(m["geocode_commune"])] for m in pd.read_csv(flux, dtype=str, chunksize=500_000)
    ]
    df = pd.concat(morceaux, ignore_index=True)
    for colonne in ("valeur", "numerateur", "denominateur"):
        df[colonne] = pd.to_numeric(df[colonne], errors="coerce")
    df["annee"] = df["annee"].astype(int)
    return df


TELECHARGEURS = {
    "ore": telecharger_ore,
    "insee": telecharger_insee,
    "ign": telecharger_ign,
    "sdes": telecharger_sdes,
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dossier", type=Path, required=True)
    parser.add_argument(
        "--sources", nargs="+", choices=list(TELECHARGEURS), default=list(TELECHARGEURS)
    )
    parser.add_argument("--cache-insee", type=Path, help="Zip INSEE gardé entre deux essais")
    args = parser.parse_args()
    args.dossier.mkdir(parents=True, exist_ok=True)

    bilan = {}
    for source in args.sources:
        compteur = Compteur()
        if source == "insee" and args.cache_insee:
            df = telecharger_insee(compteur, args.cache_insee)
        else:
            df = TELECHARGEURS[source](compteur)
        chemin = args.dossier / FICHIERS[source]
        df.to_parquet(chemin, index=False, compression="zstd")
        bilan[source] = {
            "lignes": len(df),
            "transfere_mo": round(compteur.octets / 1e6, 1),
            "fichier_mo": round(chemin.stat().st_size / 1e6, 2),
        }
        print(source, bilan[source], flush=True)
    print(json.dumps(bilan, ensure_ascii=False))


if __name__ == "__main__":
    main()
