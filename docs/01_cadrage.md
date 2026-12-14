# Note de cadrage

**Mission** : où installer les prochains points de charge en Île-de-France ?
**Client** : opérateur de bornes de recharge (client fictif)
**Version** : 2, 14 décembre 2026 (sources et hypothèses mises à jour après l'audit qualité)

## 1. La question et la décision

### Contexte

Notre client exploite des bornes de recharge pour véhicules électriques. Il prévoit d'installer **100 nouveaux points de charge en Île-de-France** et doit décider où les placer.

Il veut qu'ils soient utiles et rentables, donc placés là où :
- des conducteurs de voitures électriques ont besoin de recharger hors de chez eux ;
- l'offre actuelle est insuffisante ou déjà saturée ;
- la demande va croître d'ici 2028.

### Question posée

> Dans quelles communes et quels quartiers (IRIS) d'Île-de-France 100 nouveaux points de charge répondraient-ils au plus grand besoin non couvert, aujourd'hui et en 2028 ?

### Décision attendue

Une liste classée de zones d'implantation, avec pour chacune :
- le nombre de points recommandé ;
- la puissance conseillée (recharge lente de proximité ou recharge rapide) ;
- les raisons du choix.

L'emplacement exact à la rue, les autorisations de voirie et le raccordement au réseau électrique relèvent d'une étape suivante, hors mission.

## 2. Indicateurs prévus

| # | Indicateur | Ce qu'il mesure | Calcul prévu | Sources |
|---|---|---|---|---|
| 1 | **Besoin des conducteurs sans place de stationnement** | Ménages motorisés qui ne peuvent pas installer de prise chez eux et dépendent de la recharge publique | Ménages avec au moins une voiture moins ménages disposant d'un emplacement réservé, par IRIS | INSEE (P22_RP_VOIT1P, P22_RP_GARL, appartements et maisons) |
| 2 | **Voitures électriques par point de charge** | Pression actuelle sur l'offre publique | Voitures électriques équivalentes de la commune (électriques + 0,5 × hybrides rechargeables) divisées par ses points de charge publics | Parc SDES et IRVE statique |
| 3 | **Évolution sur un an** | Dynamique de la demande | Variation des voitures électriques équivalentes entre le 01/01/2025 et le 01/01/2026 | Parc SDES (Agence ORE pour la tendance trimestrielle récente) |
| 4 | **Puissance disponible** | Nature de l'offre : recharge lente ou rapide | Puissance installée par habitant ou par voiture électrique, et part des points rapides (50 kW et plus) | IRVE statique |
| 5 | **Saturation réelle** | Usage effectif des points existants | Part du temps où un point est occupé, calculée **uniquement sur les points actifs** (horodatage changé dans les dernières 24 h) | IRVE dynamique, collecte de 21 jours |
| 6 | **Projection 2028** | Besoin futur | Prolongement de la tendance du parc électrique par commune, appliqué au besoin de l'indicateur 1 | Parc SDES et INSEE |

Les indicateurs seront ensuite combinés en un score de priorité par zone. La pondération sera présentée au client, pour qu'il puisse la discuter et l'ajuster.

## 3. Périmètre

- **Territoire** : les 8 départements d'Île-de-France (75, 77, 78, 91, 92, 93, 94, 95).
- **Niveaux d'analyse** :
  - la **commune**, pour le parc de voitures et l'offre ;
  - l'**IRIS** (quartier d'environ 2 000 habitants), pour le besoin des ménages et le choix final dans les communes découpées.

  Les petites communes forment chacune un seul IRIS.
- **Offre prise en compte** : les points de charge ouverts au public déclarés dans la base nationale IRVE. Les bornes privées (domicile, entreprise) n'y figurent pas.
- **Période** :
  - l'offre au 14 décembre 2026 ;
  - l'usage observé du 14 décembre 2026 au 3 janvier 2027 ;
  - le parc de voitures de fin 2020 à 2026 ;
  - la projection à l'horizon 2028.

## 4. Hypothèses

1. **Recharge publique** : un ménage motorisé sans emplacement de stationnement réservé ne peut pas recharger chez lui, donc il dépend de la recharge publique.
2. **Rattachement des points de charge** : chaque point est rattaché à sa commune et à son IRIS à partir de ses coordonnées GPS. Le code commune déclaré par l'aménageur ne sert pas, parce qu'il manque dans 27 % des cas et que le code postal n'est pas un code commune.
3. **Point actif** : un point dont l'horodatage a changé dans les dernières 24 h. Un point inactif ne renvoie pas de données fiables : il sert pour l'offre, mais pas pour la saturation.
4. **Période de collecte** : trois semaines de décembre et de début janvier donnent un ordre de grandeur de l'usage. Elles comprennent les fêtes, où les déplacements ne sont pas ceux d'une période normale. Ce biais sera signalé.
5. **Projection 2028** : la tendance récente du parc électrique se poursuit. Une variante prudente et une variante haute seront présentées.
6. **Poids des hybrides rechargeables** : un hybride rechargeable compte pour **0,5** voiture électrique. Il recharge moins souvent et peut rouler à l'essence, il dépend donc moins de la recharge publique. Les volumes viennent du parc SDES en circulation, qui sépare les deux motorisations. Les données ORE comptent les hybrides comme des électriques et comptent aussi des voitures qui ne roulent plus, voir l'audit qualité.
   - *Sensibilité* : l'indicateur 2 (voitures équivalentes par point de charge, au 01/01/2026) a été calculé avec les coefficients 0, 0,5 et 1. Le top 15 des communes est **stable** :
     - entre 0 et 0,5, **1 commune change** : Guérard sort, Saint-Aubin entre ;
     - entre 0,5 et 1, **1 commune change** : Gambais sort, Wissous entre ;
     - entre 0 et 1, **2 communes changent**.

     Le choix du coefficient pèse donc peu sur le classement.
   - *Réserve* : ce top 15 est dominé par de petites communes qui n'ont que 2 points de charge, car un petit dénominateur gonfle le ratio. Le score final de la phase 2 devra combiner ce ratio avec un volume minimal de besoin.
7. **Paris par arrondissement** : le parc SDES n'est publié que pour Paris entier (code 75056). Les voitures électriques et hybrides de Paris sont réparties entre les 20 arrondissements, et entre leurs IRIS, au prorata des **ménages disposant d'au moins une voiture** du recensement INSEE 2023. On suppose ainsi que la part des voitures électriques est la même dans tous les arrondissements. C'est probablement faux à la marge, avec plus de voitures électriques dans l'ouest parisien, et à revoir si une source par arrondissement devient disponible.

## 5. Livrables

| Livrable | Contenu | Échéance |
|---|---|---|
| Note de cadrage | Ce document | Phase 1 |
| Audit de qualité des données | Problèmes relevés par source et décisions prises | Phase 1 |
| Base de données d'analyse | Tables propres par commune et par IRIS, avec le code et les requêtes SQL qui les produisent | Phase 2 |
| Tableau de bord | Carte et indicateurs par commune et par IRIS | Phase 3 |
| Recommandation | Les 100 points répartis par zone, avec justification et analyse de sensibilité | Phase 3 |

Tout le code est public et peut être relancé : [github.com/STEPHANIE3004/mission-bornes-idf](https://github.com/STEPHANIE3004/mission-bornes-idf).

## 6. Limites connues

- **Couverture des données dynamiques** :
  - seuls 58 % des points de charge d'Île-de-France apparaissent dans le flux dynamique, et 30 % seulement sont actifs ;
  - **Paris et les Hauts-de-Seine sont les moins couverts**, avec 25 % de points actifs, alors que ce sont les départements qui comptent le plus de points ;
  - la saturation y repose donc sur un échantillon plus petit, et peut-être moins représentatif si certains opérateurs y sont absents.
- **Horodatage** : certains opérateurs ne mettent peut-être l'horodatage à jour qu'au moment d'un changement d'état. Des points en service mais peu utilisés pourraient alors être classés inactifs. Ce point sera vérifié après quelques jours de collecte.
- **Points non situés** : 2 496 points du flux dynamique national sont absents du fichier statique. On ne peut pas les situer, ils sont exclus.
- **Millésimes différents** : le recensement décrit 2022, le parc de voitures va jusqu'en 2026 et l'offre date de décembre 2026. Les écarts de calendrier et les changements de communes (fusions) seront traités dans l'audit de qualité.
- **Parc de voitures** :
  - le parc SDES est annuel (au 1er janvier), donc moins fin que les données trimestrielles d'ORE ;
  - il n'existe pas par arrondissement à Paris (hypothèse 7) ;
  - aucun secret statistique n'a été relevé : les petites valeurs sont publiées.
- **Recharge privée inconnue** : les bornes en entreprise, en copropriété ou en parking privé ne sont pas recensées. Le besoin public peut donc être surestimé dans les zones bien équipées en privé.
