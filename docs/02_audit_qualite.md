# Audit qualité des données

**Mission** : où installer les prochains points de charge en Île-de-France ?
**Version** : 1, 14 décembre 2026. Code : `src/bornes_idf/audit.py` (`python -m bornes_idf.audit --brut data/brut`), tests dans `tests/test_audit.py` et `tests/test_geo.py`.

## 1. Sources auditées et millésimes

| Source | Contenu | Date des données | Géographie | Lignes IDF |
|---|---|---|---|---:|
| IRVE statique (transport.data.gouv.fr) | Points de charge publics | 13/12/2026 | Coordonnées GPS, code INSEE déclaré | 30 153 (phase 0), 31 082 retenus |
| IRVE dynamique (transport.data.gouv.fr) | État et occupation des points | 14/12/2026, collecte jusqu'au 03/01/2027 | Par identifiant de point | 18 251 |
| Agence ORE (AAA Data) | Voitures immatriculées et rechargeables par commune | Trimestriel, 31/12/2020 au 31/08/2026 | Communes, codes non mis à jour après fusion | 28 659 |
| SDES, parc en circulation par carburant | Voitures par commune, électriques et hybrides rechargeables séparés | Annuel, 01/01/2019 au 01/01/2026 | Communes 2026, Paris en un seul code | 81 024 |
| INSEE, recensement 2023 (Melodi) | Ménages, voitures, stationnement, maisons et appartements | Recensement 2023 (enquêtes 2021 à 2025) | IRIS au 01/01/2025 | 5 265 zones |
| IGN, contours IRIS moyenne échelle | Polygones des IRIS | Édition 01/01/2026 | IRIS 2026 | 5 265 |

**Correspondance des millésimes** :
- **INSEE et IGN** : les 4 330 IRIS du recensement 2023 se retrouvent tous dans les contours IGN 2026, et les 935 communes non découpées se correspondent une à une. Aucun IRIS n'a été modifié entre 2025 et 2026 en Île-de-France. La table de passage, rangée dans `data/intermediaire/table_passage_iris.parquet`, se réduit donc à une règle de codage : `COM` devient `<commune>0000`.
- **Recensement et parc de voitures** : le recensement décrit 2023 en moyenne, le parc de voitures va jusqu'à 2026 et l'offre de recharge date de décembre 2026. Le besoin des ménages sans stationnement (indicateur 1) sera donc daté de 2023, puis projeté à 2026 et 2028 avec l'évolution du parc SDES.

## 2. Constats et décisions par source

### IRVE statique

| Contrôle | Problème | Lignes concernées | Décision |
|---|---|---:|---|
| Doublons | Identifiant id_pdc_itinerance répété | 0 / 30 153 | Garder la ligne la plus récente (date_maj) |
| Doublons | Plusieurs points de charge aux mêmes coordonnées exactes (même station) | 24 811 / 30 153 (82,3%) | Normal : une station regroupe plusieurs points. Aucun retrait |
| Coordonnées | Longitude ou latitude vide | 0 / 30 153 | Point non rattachable : exclu des analyses par IRIS, gardé au total départemental |
| Coordonnées | Coordonnées signalées « incorrectes » par la consolidation (ordre lon/lat corrigé par transport.data.gouv.fr) | 4 554 / 30 153 (15,1%) | Pas d'exclusion : 99,8 % de ces points se rattachent à un IRIS cohérent |
| Coordonnées | Département déclaré IDF mais coordonnées hors IDF (aucun IRIS à moins de 100 m) | 29 / 30 153 (0,1%) | GPS faux (adresse en IDF) : point gardé dans son département, sans IRIS |
| Localisation | Coordonnées en IDF, sans code INSEE ni code postal (oublié par la phase 0) | 805 / 34 325 (2,3%) | Ajouté au périmètre IDF : seul indice disponible |
| Localisation | Coordonnées en IDF, code INSEE et code postal hors IDF (GPS d'un autre point) | 34 / 34 325 (0,1%) | Non ajouté : les deux indices déclarés concordent, le GPS est faux |
| Localisation | Coordonnées en IDF, code INSEE faux mais code postal d'accord avec le GPS | 229 / 34 325 (0,7%) | Le département GPS fait foi |
| Localisation | Dans l'IDF déclarée : GPS en désaccord avec INSEE et code postal concordants | 6 / 30 153 (0,0%) | GPS jugé faux : département déclaré gardé, pas d'IRIS |
| Localisation | Un seul indice déclaré, en désaccord avec le GPS | 51 / 34 325 (0,1%) | Département déclaré gardé, pas d'IRIS (à revoir à la main si nombreux) |
| Puissance | Puissance vide ou nulle | 1 557 / 30 153 (5,2%) | Puissance inconnue : exclue de l'indicateur de puissance |
| Puissance | Puissance supérieure à 400 kW (480 à 700 kW : puissance de station partagée, pas de watts saisis en kW) | 98 / 30 153 (0,3%) | Gardée, plafonnée à 400 kW par point dans l'indicateur de puissance |
| Puissance | Puissance entre 0 et 1.3 kW | 2 / 30 153 (0,0%) | Mise à vide (valeur impossible pour une borne) |
| Dates | Date de mise en service vide | 10 041 / 30 153 (33,3%) | Sans effet sur l'offre actuelle ; non utilisée pour l'ancienneté |
| Dates | Date de mise en service dans le futur | 0 / 30 153 | Point compté (il est déclaré), date mise à vide |
| Dates | Date de mise en service avant 2010 | 0 / 30 153 | Date mise à vide (saisie fautive probable) |
| Dates | Date de mise à jour antérieure à la mise en service | 914 / 30 153 (3,0%) | Signalé, sans correction |
| Code commune | Code INSEE vide ou invalide | 7 530 / 30 153 (25,0%) | Commune retrouvée par les coordonnées GPS |
| Code commune | Code INSEE absent de la géographie 2026 (75056 Paris entier pour 1 008, codes postaux, ancienne commune 93059) | 1 210 / 30 153 (4,0%) | Commune retrouvée par les coordonnées GPS |
| Code commune | Code INSEE égal au code postal de l'adresse et différent de la commune GPS | 133 / 30 153 (0,4%) | Confirme le choix de la phase 0 : code commune par les coordonnées GPS |
| Code commune | Code INSEE valide mais différent de la commune GPS | 871 / 30 153 (2,9%) | La commune GPS fait foi |

### IRVE dynamique

| Contrôle | Problème | Lignes concernées | Décision |
|---|---|---:|---|
| Doublons | Identifiant répété dans le même fichier | 802 / 18 251 (4,4%) | Garder le relevé à l'horodatage le plus récent |
| Dates | Horodatage illisible | 0 / 18 251 | Ligne ignorée |
| Dates | Horodatage sans fuseau horaire (hors schéma) | 2 701 / 18 251 (14,8%) | Vérifié en UTC : aucun n'est en avance de plus de 7 min sur la collecte (en heure de Paris, les plus récents le seraient de 30 à 60 min) |
| Dates | Horodatage sans fuseau en avance de 30 à 70 min sur la collecte (signe d'une heure de Paris) | 0 / 18 251 | Aucune correction : aucun point actif ne change |
| Dates | Horodatage dans le futur (plus d'une heure) | 0 / 18 251 | Point jugé non actif |
| Dates | Horodatage de plus de 30 jours | 1 347 / 18 251 (7,4%) | Point non actif : exclu de la saturation |
| Fraîcheur | Point non actif (horodatage de plus de 24 h) | 8 287 / 17 449 (47,5%) | Exclu de la saturation, gardé pour l'offre |
| Valeurs | etat_pdc hors des valeurs du schéma | 0 / 18 251 | Traité comme inconnu |
| Valeurs | occupation_pdc hors des valeurs du schéma | 0 / 18 251 | Traité comme inconnu |

### Agence ORE

| Contrôle | Problème | Lignes concernées | Décision |
|---|---|---:|---|
| Doublons | Couple commune et date répété | 0 / 28 659 | Aucun cas |
| Code commune | Codes fictifs NON IDENTIFIE (xx997) et FORAINS (xx999) | 329 / 28 659 (1,1%) | Exclus (non localisables, moins de 0,1 % du parc électrique) |
| Code commune | Ancienne commune : 93059 Pierrefitte (fusion dans 93066 Saint-Denis), 95282 Gouzangrez (fusionnée), 75056 PARIS ND | 60 / 28 659 (0,2%) | Recodées vers la commune 2026 et additionnées ; 75056 ND exclu (10 voitures) |
| Cohérence | Voitures électriques plus nombreuses que les voitures | 0 / 28 659 | Aucun cas |
| Secret statistique | Valeurs de 1 à 4 voitures électriques (pas de masquage apparent) | 2 832 / 28 659 (9,9%) | Gardées : pas de seuil de secret dans ce jeu |
| Secret statistique | Communes de moins de 5 voitures au total | 8 / 28 659 (0,0%) | Gardées, sans effet notable |
| Dates | Calendrier irrégulier : 22 dates, trimestres de fin 2025 et début 2026 remplacés par le 31/01/2026 et le 31/08/2026 | 2 598 / 28 659 (9,1%) | Évolution sur un an calculée entre le 30/09/2024 et le 30/09/2025 |
| Cohérence | Saut trimestriel de plus de 50% (base d'au moins 50 voitures électriques) | 20 / 28 659 (0,1%) | Signalé ; lissage à décider en phase 2 |
| Définition | nb_vp_rechargeables_el inclut les hybrides rechargeables : rapport médian 1.02 avec électriques + hybrides SDES, 1.67 avec électriques seules | 1 266 / 1 266 | Utiliser le SDES (électriques et hybrides séparés) ; ORE pour la tendance trimestrielle |
| Définition | Stock immatriculé, pas parc en circulation : rapport médian 1.76 avec le SDES ; flottes rattachées au siège (Rueil-Malmaison, Clichy, Noisy-le-Grand : plus de 4 fois le parc réel) | 1 266 / 1 266 | Ne pas utiliser ORE pour les volumes par commune |

### SDES parc

| Contrôle | Problème | Lignes concernées | Décision |
|---|---|---:|---|
| Doublons | Triplet commune, année, carburant répété | 0 / 81 024 | Aucun cas |
| Code commune | Paris diffusé en un seul code 75056 (pas d'arrondissement) | 64 / 81 024 (0,1%) | Indicateurs voitures de Paris calculés pour Paris entier, puis répartis par arrondissement selon les ménages motorisés INSEE |
| Code commune | Code absent de la géographie 2026 (hors 75056) | 0 / 81 024 | Aucun cas |
| Valeurs | Nombre de véhicules vide | 0 / 81 024 | Compté comme 0 |
| Secret statistique | Valeurs de 1 à 4 véhicules | 13 416 / 81 024 (16,6%) | Gardées : pas de masquage |

### INSEE logement 2023

| Contrôle | Problème | Lignes concernées | Décision |
|---|---|---:|---|
| Doublons | Zone (GEO) répétée | 0 / 5 265 | Aucun cas |
| Valeurs | Variable utile manquante pour la zone | 0 / 5 265 | Zone exclue du calcul du besoin |
| Cohérence | Ménages avec emplacement réservé plus nombreux que les ménages | 0 / 5 265 | Aucun cas |
| Cohérence | Ménages motorisés plus nombreux que les ménages | 0 / 5 265 | Aucun cas |
| Cohérence | Maisons et appartements plus nombreux que les résidences principales | 0 / 5 265 | Aucun cas |
| Petites valeurs | Zone de moins de 50 résidences principales (IRIS d'activité, divers ou très petites communes) | 134 / 5 265 (2,5%) | Gardée, mais indicateurs en taux non interprétés seuls (regroupés à la commune) |
| Valeurs | Valeurs décimales (données pondérées du recensement) | 4 955 / 5 265 (94,1%) | Normal : arrondi seulement à l'affichage |
| Millésime | Zone INSEE (géographie 2025) sans contour IGN 2026 | 0 / 5 265 | Aucun cas : géographies identiques |
| Millésime | Contour IGN 2026 sans données INSEE 2023 | 0 / 5 265 | Aucun cas |
| Millésime | Commune non découpée : COM côté INSEE, IRIS <commune>0000 côté IGN | 935 / 5 265 (17,8%) | Rapprochées par la table de passage |

### IGN contours IRIS

| Contrôle | Problème | Lignes concernées | Décision |
|---|---|---:|---|
| Doublons | code_iris répété | 0 / 5 265 | Aucun cas |
| Géométrie | Géométrie vide ou invalide | 0 / 5 265 | Aucun cas |
| Code commune | Paris découpé en 20 arrondissements (751xx), pas de code 75056 | 992 / 5 265 (18,8%) | Les arrondissements sont gardés ; regroupés en 75056 pour joindre le SDES |

## 3. Définition des voitures électriques dans les données ORE

**Question** : `nb_vp_rechargeables_el` compte-t-il les seules voitures 100 % électriques, ou aussi les hybrides rechargeables ?

La fiche du jeu sur data.gouv.fr et le portail de l'Agence ORE ne définissent pas le champ, et le dictionnaire des variables est vide. J'ai donc vérifié sur les chiffres, en comparant ORE au 31/12/2024 avec le parc SDES au 01/01/2025, qui sépare les deux motorisations. La comparaison porte sur les 1 266 communes communes aux deux sources.

| Rapport médian par commune | Valeur |
|---|---:|
| ORE / électriques SDES | 1,67 |
| **ORE / (électriques + hybrides rechargeables) SDES** | **1,02** |

**Conclusion : les hybrides rechargeables sont inclus.** En Île-de-France, ils sont aussi nombreux que les électriques : 199 652 contre 198 489 au 01/01/2025. ORE double donc à peu près le nombre de voitures qui ont vraiment besoin d'une borne pour rouler.

**Second écart** : ORE compte le stock de voitures immatriculées, pas le parc en circulation. Son parc total vaut en médiane 1,76 fois celui du SDES. Les flottes de location longue durée sont rattachées au siège de leur société, ce qui gonfle fortement quelques communes :

| Commune | Voitures ORE | Rapport ORE / SDES |
|---|---:|---:|
| Rueil-Malmaison | 225 628 | 4,5 |
| Clichy | 149 644 | 4,8 |
| Noisy-le-Grand | 141 389 | 4,5 |
| Courbevoie | 108 379 | 2,4 |
| Poissy | 108 342 | 2,3 |

**Décision validée le 14/12/2026** :
- **Volumes par commune (indicateurs 2, 3 et 6)** : utiliser le **SDES**. Il compte le parc en circulation, il sépare électriques et hybrides rechargeables, il est daté du 1er janvier et il couvre 2019 à 2026.
- **Hybrides rechargeables** : un électrique compte pour 1 et un hybride rechargeable pour 0,5 (hypothèse centrale). Avec les coefficients 0 et 1, le top 15 des communes ne change que d'une ou deux communes (voir la note de cadrage, hypothèse 6).
- **ORE** : le garder seulement pour la tendance trimestrielle récente, en taux d'évolution. Les communes sièges de flottes en sont exclues.

Sans ce changement, le besoin serait surestimé d'environ deux fois, et beaucoup plus dans les communes sièges de flottes.

## 4. Rattachement GPS des points de charge vers les IRIS

**Méthode** :
- Chaque point du fichier statique est placé dans un contour IRIS IGN 2026 d'après ses coordonnées, avec une projection en Lambert 93.
- Un point qui tombe hors de tout contour est rattaché au plus proche s'il est à moins de 100 m. Ce cas ne s'est jamais produit.
- L'IRIS donne la commune 2026, ainsi que l'arrondissement à Paris.

**Règle de localisation** : on ne se fie pas aveuglément au GPS. Trois indices sont confrontés : le département du code INSEE, celui du code postal de l'adresse et celui des coordonnées GPS.

| Cas | Décision |
|---|---|
| Les indices présents concordent | IRIS GPS retenu |
| Aucun code INSEE ni code postal | IRIS GPS retenu (seul indice) |
| INSEE et code postal en désaccord, le GPS en confirme un | IRIS GPS retenu |
| INSEE et code postal d'accord, le GPS les contredit | GPS jugé faux : département déclaré, pas d'IRIS |
| Un seul indice déclaré, en désaccord avec le GPS | Département déclaré, pas d'IRIS |

Exemples relevés :
- **GPS faux** : « Aire de Lyon Dagneux, 01120 » a ses coordonnées dans les Yvelines.
- **Code INSEE faux** : « Saint-Berthevin, 53940 » est déclaré en Seine-Saint-Denis par son code INSEE, alors que son GPS et son code postal sont en Mayenne.

| Dép. | Points phase 0 | Points retenus | IRIS, GPS confirmé | IRIS, GPS seul indice | Sans IRIS | Taux de rattachement |
|---|---:|---:|---:|---:|---:|---:|
| 75 | 7 928 | 8 331 | 7 928 | 403 | 0 | 100,00% |
| 77 | 4 604 | 4 657 | 4 651 | 0 | 6 | 99,87% |
| 78 | 3 802 | 3 843 | 3 744 | 41 | 58 | 98,49% |
| 91 | 2 961 | 2 890 | 2 874 | 12 | 4 | 99,86% |
| 92 | 3 813 | 4 006 | 3 818 | 181 | 7 | 99,83% |
| 93 | 2 018 | 2 121 | 2 010 | 103 | 8 | 99,62% |
| 94 | 2 716 | 2 836 | 2 817 | 19 | 0 | 100,00% |
| 95 | 2 311 | 2 398 | 2 349 | 46 | 3 | 99,87% |
| **IDF** | 30 153 | 31 082 | 30 191 | 805 | 86 | **99,72%** |

**Résultat** :
- **IRIS et commune** : 30 996 points de charge sur 31 082 (99,72 %) retrouvent un IRIS et leur commune. Les 86 autres gardent leur département déclaré, sans IRIS.
- **Périmètre** : il passe de 30 153 points en phase 0 à 31 082. On ajoute 805 points sans code INSEE ni code postal, situés en Île-de-France par leur seul GPS, dont 403 à Paris et 181 dans les Hauts-de-Seine. On retire ou reclasse les points que le GPS place dans un autre département, avec l'accord du code postal.
- **Commune déclarée** : le code INSEE déclaré diffère de la commune GPS pour 871 points, et 1 008 points parisiens portent le code 75056 (Paris entier). Le rattachement GPS est indispensable pour travailler à l'arrondissement et à l'IRIS.

## 5. Conséquences pour la phase 2

1. **Table de référence IDF** : la reconstruire avec la règle de localisation ci-dessus, soit 31 082 points avec IRIS et commune GPS. La couverture du dynamique sera recalculée sur ce périmètre.
2. **Parc de voitures** : SDES au lieu d'ORE pour les volumes, électriques et hybrides rechargeables séparés, hybride compté pour 0,5 (décision validée).
3. **Paris** : le parc SDES n'existe que pour Paris entier. Il sera réparti par arrondissement et par IRIS selon les ménages motorisés du recensement.
4. **Puissance** : plafonnée à 400 kW par point. Les puissances vides (5,2 %) sont exclues de l'indicateur de puissance.
5. **Évolution sur un an** : du 01/01/2025 au 01/01/2026 avec le SDES, ou du 30/09/2024 au 30/09/2025 avec ORE.
