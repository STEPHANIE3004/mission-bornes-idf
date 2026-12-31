# Mission bornes IDF

Mission de conseil data (client fictif : un opérateur de bornes) : où installer les prochaines bornes de recharge en Île-de-France ?

**Résultat provisoire (31/12/2026)** : commencer par Massy, Gennevilliers, Antony et Châtenay-Malabry, qui reçoivent 54 des 100 points. Détail dans [docs/03_recommandation.md](docs/03_recommandation.md).

![Carte des 100 points recommandés](docs/carte_recommandation.png)

## Structure

| Dossier | Contenu |
|---|---|
| `src/bornes_idf/` | Code Python (collecte, filtrage, analyses) |
| `sql/` | Requêtes SQL d'analyse |
| `tests/` | Tests pytest |
| `docs/` | Notes de mission, sources, livrables |
| `data/` | Données brutes et photos locales, ignoré par git |

## Installation

Python 3.12 ou plus.

```bash
python -m venv .venv
.venv/Scripts/activate      # Windows ; sous Linux : source .venv/bin/activate
pip install -e ".[dev]"
```

## Phase 0 : collecte

Sources : `docs/sources.md`. Résultats de couverture : `docs/couverture_phase0.md`.

Deux workflows GitHub Actions écrivent sur la branche `donnees-collecte` (décrite dans `docs/branche_donnees.md`) :

| Workflow | Fréquence | Télécharge | Produit |
|---|---|---|---|
| `reference-quotidienne.yml` | 1 fois par jour | statique (131 Mo) | `reference/reference_idf.parquet` |
| `collecte-30min.yml` | toutes les 30 min | dynamique (10 Mo) | `collecte/AAAA-MM-JJ.parquet` |

La collecte dure 21 jours : les deux workflows se désactivent seuls après la date `DATE_FIN_COLLECTE` (2027-01-03 par défaut, modifiable par une variable de dépôt).

Commandes locales, sur des fichiers déjà téléchargés dans `data/brut/` :

```bash
python -m bornes_idf.reference --statique data/brut/irve_statique_2026-12-14.csv --sortie data/reference/reference_idf.parquet
python -m bornes_idf.collecte --reference data/reference/reference_idf.parquet --dossier data/collecte --dynamique data/brut/irve_dynamique_2026-12-14.csv
python -m bornes_idf.couverture --statique data/brut/irve_statique_2026-12-14.csv --dynamique data/brut/irve_dynamique_2026-12-14.csv
pytest
```

## Phase 1 : cadrage et audit

- Note de cadrage : `docs/01_cadrage.md`
- Audit qualité et rattachement GPS vers IRIS : `docs/02_audit_qualite.md`

```bash
pip install -e ".[dev]"
python -m bornes_idf.sources --dossier data/brut      # ORE, INSEE 2023, IGN, SDES, limités à l'IDF (environ 7 Mo)
python -m bornes_idf.audit --brut data/brut           # constats dans data/audit/, tables dans data/intermediaire/
```

## Phase 2 : indicateurs et recommandation

- Recommandation, sensibilité et limites : `docs/03_recommandation.md`

La branche `donnees-collecte` doit être copiée dans `data/` (dossier `collecte/`).

```bash
python -m bornes_idf.priorite --brut data/brut --intermediaire data/intermediaire --collecte data/collecte --sortie data/resultats
python -m bornes_idf.carte --brut data/brut --resultats data/resultats --sortie docs/carte_recommandation.png
```
