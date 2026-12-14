# Branche donnees-collecte

Cette branche ne contient que les données produites par GitHub Actions. Le code est sur `main`.
Elle n'a qu'un seul commit, remplacé à chaque passage : l'historique ne garde pas les anciennes versions, le dépôt reste léger.

## Contenu

| Fichier | Produit par | Contenu |
|---|---|---|
| `reference/reference_idf.parquet` | `reference-quotidienne.yml`, chaque jour à 03:17 UTC | Points de charge d'Île-de-France tirés du fichier statique IRVE |
| `collecte/AAAA-MM-JJ.parquet` | `collecte-30min.yml`, toutes les 30 minutes | Un fichier par journée (date à Paris) |

### Référence IDF

`id_pdc_itinerance`, `departement`, `source_departement` (`insee` ou `code_postal`), `code_commune` (code INSEE déclaré, vide sinon), `puissance_kw`, `longitude`, `latitude`, `coordonnees_fiables`. La date de génération est dans les métadonnées Parquet (`bornes_idf.genere_le`).

### Fichier du jour

Parquet compressé en zstd, colonnes :

| Colonne | Type | Sens |
|---|---|---|
| `horodatage_collecte` | horodatage UTC | Instant du passage du collecteur |
| `type_ligne` | `complete` ou `changement` | `complete` : photo de tous les points au premier passage de la journée ; `changement` : point nouveau, ou dont l'état, l'occupation ou l'horodatage a changé |
| `id_pdc_itinerance` | texte | Identifiant du point de charge |
| `etat_pdc` | texte | `en_service`, `hors_service`, `inconnu` |
| `occupation_pdc` | texte | `libre`, `occupe`, `reserve`, `inconnu` |
| `horodatage` | horodatage UTC | Dernière mise à jour déclarée par l'opérateur |

Pour retrouver l'état de tous les points à un instant T : prendre les lignes avec `horodatage_collecte <= T`, puis la dernière ligne de chaque point.

Un point qui disparaît du flux n'est pas noté : il garde son dernier état connu.
