"""Tests du garde-fou qui refuse un envoi de la branche donnees-collecte avec perte de données."""

import shutil
import subprocess
import sys

import pandas as pd
import pytest

from bornes_idf.verification import verifier


def jour(racine, nom, lignes):
    dossier = racine / "collecte"
    dossier.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"id_pdc_itinerance": [f"P{i}" for i in range(lignes)]}).to_parquet(
        dossier / nom, index=False
    )


@pytest.fixture
def avant(tmp_path):
    racine = tmp_path / "avant"
    jour(racine, "2026-12-14.parquet", 100)
    jour(racine, "2026-12-15.parquet", 120)
    (racine / "reference").mkdir()
    (racine / "reference" / "reference_idf.parquet").write_bytes(b"ref")
    (racine / ".git").mkdir()
    (racine / ".git" / "HEAD").write_text("ref")
    return racine


@pytest.fixture
def apres(avant, tmp_path):
    racine = tmp_path / "apres"
    shutil.copytree(avant, racine, ignore=shutil.ignore_patterns(".git"))
    return racine


def test_envoi_accepte_si_les_donnees_grossissent(avant, apres):
    jour(apres, "2026-12-15.parquet", 150)  # le fichier du jour s'allonge
    jour(apres, "2026-12-16.parquet", 90)  # un nouveau jour arrive
    assert verifier(avant, apres) == []


def test_premier_envoi_sans_branche_existante(tmp_path, apres):
    assert verifier(tmp_path / "inexistant", apres) == []


def test_refus_si_un_jour_precedent_disparait(avant, apres):
    (apres / "collecte" / "2026-12-14.parquet").unlink()
    jour(apres, "2026-12-15.parquet", 500)  # même si le total augmente
    problemes = verifier(avant, apres)
    assert "fichier disparu : collecte/2026-12-14.parquet" in problemes


def test_refus_si_un_autre_fichier_disparait(avant, apres):
    shutil.rmtree(apres / "reference")
    assert verifier(avant, apres) == ["fichier disparu : reference/reference_idf.parquet"]


def test_refus_si_le_total_de_lignes_baisse(avant, apres):
    jour(apres, "2026-12-15.parquet", 50)
    problemes = verifier(avant, apres)
    assert "lignes perdues dans 2026-12-15.parquet : 120 -> 50" in problemes
    assert "total des lignes en baisse : 220 -> 150" in problemes


def test_refus_si_branche_videe(avant, tmp_path):
    vide = tmp_path / "vide"
    vide.mkdir()
    assert len(verifier(avant, vide)) == 4  # 3 fichiers disparus + total en baisse


def test_dossier_git_ignore(avant, apres):
    assert ".git/HEAD" not in str(verifier(avant, apres))


def test_ligne_de_commande_echoue_en_cas_de_perte(avant, apres):
    (apres / "collecte" / "2026-12-14.parquet").unlink()
    commande = [sys.executable, "-m", "bornes_idf.verification", "--avant", avant, "--apres", apres]
    resultat = subprocess.run(
        commande, check=False, capture_output=True, text=True, encoding="utf-8"
    )
    assert resultat.returncode == 1
    assert "ENVOI REFUSÉ" in resultat.stderr
