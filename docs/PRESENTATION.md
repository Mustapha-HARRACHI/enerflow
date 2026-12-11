# EnerFlow — Présentation académique

**ECE Paris — École d’ingénieurs**<br>
**Année universitaire 2026–2027 · ING4 — Data & IA**<br>
**Module : Framework Big Data · Groupe 5**<br>
**Auteurs : Mustapha HARRACHI et Eddy ENG-LLORET**

## Problématique et objectif

**Question de recherche :** Quelle part de la consommation électrique de trois régions est couverte par leur production renouvelable au premier semestre 2025, et comment produire ces résultats de manière reproductible et vérifiable ? Le projet met en œuvre une chaîne **Bronze/Silver/Gold** qui ingère les données de RTE, contrôle leur qualité, les stocke en Parquet et produit des indicateurs quotidiens et régionaux. Onyxia S3 héberge les données des couches traitées; DuckDB, exécuté sur un nœud, réalise les transformations.

## Données et méthode

La source est le jeu RTE **éCO2mix régional consolidé et définitif**, publié sur [ODRÉ](https://odre.opendatasoft.com/explore/dataset/eco2mix-regional-cons-def/) sous **Licence Ouverte 2.0**. L’instantané original a été acquis le **20 novembre 2026** et couvre la Bretagne, les Hauts-de-France et l’Occitanie, du 1er janvier au 30 juin 2025, avec un pas de 30 minutes. Les téléchargements suivants peuvent différer dans leur ordre d’export. Les **26 070 lignes** brutes contiennent 11 champs. Six enregistrements à l’heure locale inexistante du changement d’heure sont rejetés; les 26 064 lignes Silver restantes forment 543 journées régionales complètes, chacune avec 48 mesures.

Les mesures en MW sont intégrées sur des demi-heures pour estimer l’énergie quotidienne en MWh. Gold conserve les totaux de consommation et de production renouvelable, ainsi que leur ratio comptable. Une validation indépendante utilise Python `Decimal` directement depuis le CSV brut pour recalculer les synthèses régionales.

## Résultats vérifiés

| Région | Couverture renouvelable agrégée |
|---|---:|
| Occitanie | 64,10 % |
| Hauts-de-France | 27,42 % |
| Bretagne | 25,49 % |

Ces ratios comparent la production renouvelable et la consommation agrégées sur la période; ils ne représentent pas l’origine physique de l’électricité consommée.

Une extension secondaire teste une prévision quotidienne J+1 par Ridge face à une référence hebdomadaire. Sur les 90 journées-région de juin 2025, la référence obtient une MAE de **3 509,13 MWh**, contre **4 298,49 MWh** pour Ridge. La prévision n’améliore donc pas la référence sur ce test.

## Architecture et reproduction

Bronze conserve le CSV brut localement avant son dépôt S3. Lorsque `ENERFLOW_DATA` pointe vers le bucket, Silver et Gold sont calculés directement dans S3 avec DuckDB `httpfs`. Les sorties sont ensuite synchronisées vers `data/` pour la validation indépendante, le benchmark, les tests et l’extension de prévision, qui utilisent des chemins locaux. Le mode local complet ne demande pas de compte S3.

La validation finale du commit `352f9e6` a été exécutée sur Onyxia le **11 décembre 2026** (Python 3.12.3, namespace `user-m-harrachi-ece`). Les résultats confirmés sont 26 064 lignes Silver, 6 rejets, 0 doublon, 543 lignes Gold, 3 synthèses et 0 journée-région incomplète; Silver et Gold ont été calculés directement sur S3. Le recalcul indépendant Decimal a réussi et les 12 tests ont passé en 3,02 s. La prévision s’est exécutée avec alpha 100; sa MAE Ridge (4 298,49 MWh) dépasse celle de la référence hebdomadaire (3 509,13 MWh).

Les étapes complètes sont décrites dans [docs/TECHNICAL.md](TECHNICAL.md), y compris la configuration S3, les contrôles, les commandes, les limites et le protocole de prévision. Les scripts sont dans [`src/`](../src/). Les captures [01–06](../evidence/) sont historiques (20 novembre); les preuves de validation finale sont [07](../evidence/07_silver_s3.png), [07b](../evidence/07b_silver_s3_files.png), [08](../evidence/08_gold_s3.png), [09](../evidence/09_s3_bucket.png), [10](../evidence/10_validation.png), [11](../evidence/11_tests.png) et [12](../evidence/12_forecast_onyxia.png). Les captures recadrées ne montrent pas toutes la date et le namespace.

## Limites

L’analyse porte sur six mois et trois régions. La validation indépendante contrôle les agrégats, mais ne remplace pas une validation métier par le producteur de données. Le test de prévision est rétrospectif, couvre un seul mois et suppose que la mesure de la veille est disponible. Les résultats ne constituent pas un service opérationnel.
