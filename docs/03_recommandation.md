# Recommandation : où placer 100 nouveaux points de charge

**Mission** : où installer les prochains points de charge en Île-de-France ? (client fictif)
**Version** : provisoire, 31 décembre 2026. La collecte se termine le 3 janvier 2027 : relancer le calcul ensuite.

## 1. La réponse

**Commencer par quatre communes du sud et du nord-ouest de Paris : Massy (20 points), Gennevilliers (12), Antony (12) et Châtenay-Malabry (10).** Elles reçoivent 54 des 100 points et restent choisies dans au moins 8 calculs sur 9 quand on change les hypothèses.

![Carte](carte_recommandation.png)

| Commune | Points | Calculs où elle est retenue |
|---|---:|---:|
| Massy | 20 | 9 / 9 |
| Gennevilliers | 12 | 9 / 9 |
| Châtenay-Malabry | 10 | 9 / 9 |
| Sarcelles | 4 | 9 / 9 |
| Versailles | 2 | 9 / 9 |
| Antony | 12 | 8 / 9 |
| Aulnay-sous-Bois, La Courneuve, Maisons-Alfort | 4 chacune | 8 / 9 |
| Chatou, La Celle-Saint-Cloud | 2 chacune | 8 / 9 |
| 11 autres communes | 24 au total | 3 à 7 / 9 |

- **76 points sur 100** vont dans les 11 communes les plus solides.
- **Les 24 autres** sont à discuter avec le client : ils changent selon les hypothèses.
- **Type de borne** : recharge lente de proximité (7 à 22 kW). Le besoin mesuré est celui d'habitants sans place de parking, qui rechargent près de chez eux, et chaque quartier choisi a déjà au moins un point rapide à moins de 3 km.

## 2. La méthode en cinq étapes

1. **Besoin** : voitures électriques de la commune, multipliées par la part des ménages motorisés sans place de stationnement réservée, dans chaque quartier.
2. **2028** : la hausse de 2025 à 2026 est prolongée sur deux ans.
3. **Offre** : points de charge publics à moins de 800 mètres du quartier.
4. **Saturation** : part du temps où les points actifs sont occupés. Elle corrige le classement de 25 % au plus.
5. **Placement** : 50 stations de 2 points, posées une par une là où la pression est la plus forte. Chaque station posée réduit la pression autour d'elle.

Code : `sql/indicateurs_commune.sql`, `src/bornes_idf/saturation.py`, `src/bornes_idf/priorite.py`.

## 3. Le piège évité : les flottes d'entreprise

Un premier calcul plaçait Poissy et Guyancourt tout en haut. Or Poissy compte 2,7 voitures par ménage motorisé et Guyancourt 2,3, contre 1,5 en médiane : des voitures d'entreprise y sont immatriculées, sans être celles des habitants.

Au-dessus de 1,9 voiture par ménage motorisé (197 communes), le parc électrique est donc ramené au taux du reste du département. Sans cette correction, un tiers des points recommandés changeraient de commune.

## 4. Ce qui change si on change les hypothèses

| Hypothèse modifiée | Points qui restent dans la même commune |
|---|---:|
| Croissance plus forte | 96 % |
| Hybrides rechargeables comptés 1 au lieu de 0,5 | 94 % |
| Croissance plus faible | 92 % |
| Hybrides rechargeables non comptés | 92 % |
| Saturation ignorée | 72 % |
| Flottes d'entreprise non corrigées | 66 % |
| Distance de 500 m au lieu de 800 m | 60 % |
| Distance de 1 200 m au lieu de 800 m | 44 % |

**La distance que les conducteurs acceptent de parcourir à pied est l'hypothèse la plus importante.** C'est la première à valider avec le client, avant de choisir les rues.

## 5. Limites

- **Collecte moins fréquente que prévu** : 67 passages en 18 jours, soit 2 à 6 par jour au lieu de 48, car GitHub n'a pas lancé toutes les exécutions programmées. La saturation est donc un ordre de grandeur (23 % d'occupation en moyenne sur les observations), pas une mesure heure par heure.
- **Période de fêtes** : l'usage de fin décembre n'est pas celui d'une période normale.
- **Points observés** : 13 194 points sur 31 516 ont assez de relevés. Dans les communes où moins de 5 points sont observés, la valeur du département est utilisée.
- **Paris n'apparaît pas** : la saturation y est élevée, mais l'offre à moins de 800 mètres y est bien plus dense. Le parc électrique y est aussi réparti entre arrondissements par estimation.
- **Distances à vol d'oiseau**, depuis un point intérieur du quartier.
- **Hors mission** : voirie, raccordement électrique, coût et rentabilité.
