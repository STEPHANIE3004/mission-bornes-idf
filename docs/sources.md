# Sources de données

Relevé du 14/12/2026 sur le Point d'Accès National (transport.data.gouv.fr).

Jeu de données : **Base Nationale des Points de Recharge pour Véhicules Électriques en France (IRVE)**, publié par le Point d'Accès National.
Page : https://transport.data.gouv.fr/datasets/base-nationale-des-points-de-recharge-pour-vehicules-electriques-en-france-irve

## Fichiers retenus

| Fichier | URL stable | URL d'origine (proxy) | Schéma | Taille |
|---|---|---|---|---|
| Statique consolidé (dédoublonné) | https://transport.data.gouv.fr/resources/84013/download | https://proxy.transport.data.gouv.fr/resource/consolidation-transport-irve-statique | etalab/schema-irve-statique 2.3.1 | 131 Mo, 182 186 lignes, 49 colonnes |
| Dynamique consolidé | https://transport.data.gouv.fr/resources/84098/download | https://proxy.transport.data.gouv.fr/resource/consolidation-nationale-irve-dynamique | etalab/schema-irve-dynamique 2.3.1 | 10 Mo, 140 848 lignes, 8 colonnes |

Le serveur ignore les requêtes partielles (`Range`) : chaque appel télécharge le fichier entier.

## Colonnes du fichier dynamique

| Colonne | Remplissage | Exemple |
|---|---|---|
| `id_pdc_itinerance` | 100 % | FREVZEQAQB1 |
| `etat_pdc` | 100 % | en_service, hors_service, inconnu |
| `occupation_pdc` | 100 % | libre |
| `horodatage` | 100 % | 2026-12-09 10:12:44+00:00 |
| `etat_prise_type_2` | 29 % | fonctionnel |
| `etat_prise_type_combo_ccs` | 24 % | inconnu |
| `etat_prise_type_chademo` | 14 % | inconnu |
| `etat_prise_type_ef` | 16 % | inconnu |

## Colonnes utiles du fichier statique (49 au total)

Clé et localisation : `id_pdc_itinerance`, `id_station_itinerance`, `code_insee_commune` (73 % rempli), `adresse_station`, `consolidated_longitude`, `consolidated_latitude`, `consolidated_is_lon_lat_correct`.
Caractéristiques : `nbre_pdc`, `puissance_nominale`, `prise_type_*`, `implantation_station`, `condition_acces`, `horaires`, `gratuit`, `tarification`, `date_mise_en_service`.
Acteurs : `nom_amenageur`, `nom_operateur`, `nom_enseigne`.
Traçabilité : `date_maj`, `datagouv_*`, `deduplication_status`.

## Points d'attention relevés

1. **Lien statique / dynamique** : par `id_pdc_itinerance`. 122 329 identifiants dynamiques sur 124 825 se retrouvent dans le statique.
2. **Doublons dynamiques** : 16 023 lignes répètent un identifiant déjà présent ; il faut garder l'horodatage le plus récent.
3. **Horodatages hétérogènes** : 4 formats (avec ou sans fuseau, séparateur `T` ou espace), certains très anciens (2016). À normaliser en UTC.
4. **Département** : `code_insee_commune` manque dans 27 % des lignes. Repli par le code postal de `adresse_station` : 22 623 points IDF avec l'INSEE seul, 30 153 avec le repli.
5. **Encodage** : quelques lignes du statique contiennent des caractères mal encodés (`Acc�s`, `€` en cp1252). Sans effet sur les colonnes de jointure.
