# Mission bornes IDF

Mission de conseil data (client fictif : un opérateur de bornes) : où installer les prochaines bornes de recharge en Île-de-France ?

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

En cours. Les sources sont décrites dans `docs/sources.md`.
