# Couverture des données dynamiques en Île-de-France (phase 0)

Mesure faite avec `python -m bornes_idf.couverture` sur les fichiers du 14/12/2026 (statique et dynamique consolidés du Point d'Accès National).

Trois niveaux, par département :

1. **Points statique** : points de charge de la référence IDF (fichier statique) ;
2. **Dans le dynamique** : points de la référence présents dans le fichier dynamique ;
3. **Actifs 24 h** : points dont l'horodatage a changé dans les 24 h avant le relevé. La saturation sera calculée uniquement sur eux.

Relevé dynamique du 2026-12-14 04:52 UTC.

| Dép. | Nom | Points statique | Dans le dynamique | % | Actifs 24 h | % du statique | % du dynamique |
|---|---|---:|---:|---:|---:|---:|---:|
| 75 | Paris | 7 928 | 3 412 | 43% | 2 002 | 25% | 59% |
| 77 | Seine-et-Marne | 4 604 | 3 524 | 77% | 1 760 | 38% | 50% |
| 78 | Yvelines | 3 802 | 2 115 | 56% | 997 | 26% | 47% |
| 91 | Essonne | 2 961 | 1 630 | 55% | 1 047 | 35% | 64% |
| 92 | Hauts-de-Seine | 3 813 | 1 742 | 46% | 963 | 25% | 55% |
| 93 | Seine-Saint-Denis | 2 018 | 1 517 | 75% | 735 | 36% | 48% |
| 94 | Val-de-Marne | 2 716 | 1 984 | 73% | 797 | 29% | 40% |
| 95 | Val-d'Oise | 2 311 | 1 525 | 66% | 861 | 37% | 56% |
| **IDF** | **Île-de-France** | 30 153 | 17 449 | 58% | 9 162 | 30% | 53% |

Département trouvé par le code INSEE pour 22 623 points, par le code postal pour 7 530.
Au national, 2 496 points du dynamique (sur 124 825) sont absents du statique : impossible de les situer.
