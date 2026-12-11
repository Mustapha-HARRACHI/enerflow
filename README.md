# EnerFlow — Pipeline régional de données énergétiques

**ECE Paris — École d’ingénieurs · Année 2026–2027 · ING4 — Data & IA**<br>
**Module : Framework Big Data · Groupe 5**<br>
**Auteurs : Mustapha HARRACHI et Eddy ENG-LLORET**

## Objectif

**Question de recherche :** Quelle part de la consommation électrique de trois régions est couverte par leur production renouvelable au premier semestre 2025, et comment produire ces résultats de manière reproductible et vérifiable ?

Le projet construit un pipeline **Bronze/Silver/Gold** reproductible. DuckDB, exécuté sur un nœud, lit, contrôle et agrège les données; Parquet stocke les tables analytiques et Onyxia S3 fournit le stockage objet.

## Données et résultats

Le jeu de données provient de RTE, **éCO2mix régional consolidé et définitif**, via [ODRÉ](https://odre.opendatasoft.com/explore/dataset/eco2mix-regional-cons-def/), sous [Licence Ouverte 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence/). L’instantané original a été acquis le **20 novembre 2026**; il couvre la Bretagne, les Hauts-de-France et l’Occitanie, du 1er janvier au 30 juin 2025, à une fréquence de 30 minutes : **26 070 observations brutes, 11 colonnes, 2 138 478 octets**. Cette date désigne l’acquisition de référence, distincte des téléchargements suivants qui peuvent différer par leur ordre ou leur empreinte. Le CSV brut n’est pas suivi par Git.

Six mesures locales de l’heure inexistante au changement d’heure sont rejetées. Silver contient **26 064 lignes**; Gold contient **543 journées régionales complètes** et trois synthèses. La couverture renouvelable agrégée est de **64,10 % en Occitanie, 27,42 % dans les Hauts-de-France et 25,49 % en Bretagne**. Elle compare production et consommation agrégées; elle ne représente pas un traçage physique de l’électricité consommée.

## Architecture et technologies

| Couche | Traitement et sortie |
|---|---|
| Bronze | Export CSV RTE conservé brut (`data/raw/`), puis dépôt dans le stockage S3. |
| Silver | DuckDB typage, contrôles qualité, rejet des lignes invalides; Parquet et rapport qualité JSON. |
| Gold | Agrégats journaliers UTC et synthèses régionales en Parquet; contrôle des intervalles et des totaux. |

`src/s3_utils.py` configure DuckDB `httpfs` et l’accès S3 à partir des identifiants Onyxia locaux. Le pipeline peut aussi s’exécuter entièrement sur disque. Le benchmark compare les agrégations CSV et Parquet. Une extension secondaire évalue une prévision J+1 Ridge face à une référence hebdomadaire; elle ne constitue pas l’objectif principal du projet.

## Reproduction essentielle

Avec Python 3.12 et Git, depuis un terminal local ou Onyxia :

```bash
git clone https://github.com/Mustapha-HARRACHI/enerflow.git
cd enerflow
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python src/01_extract_rte.py
unset ENERFLOW_DATA
python src/02_build_silver.py
python src/03_build_gold.py
python src/04_validate_independent.py
python -m pytest -q
```

Le parcours S3 Onyxia, les commandes complètes, le benchmark et l’extension de prévision sont détaillés dans [docs/TECHNICAL.md](docs/TECHNICAL.md). En mode local, aucun identifiant S3 n’est requis.

## Validation et extension

La validation indépendante recalcule les agrégats depuis le CSV avec Python `Decimal`. Sur les 90 journées-région de juin 2025, la référence hebdomadaire atteint une MAE de **3 509,13 MWh**, contre **4 298,49 MWh** pour Ridge. Ce résultat secondaire ne montre pas de gain du modèle sur cette période.

## Exécution finale sur Onyxia

Le commit `352f9e6` a été exécuté le **11 décembre 2026** dans le namespace `user-m-harrachi-ece` avec Python 3.12.3. L’original Bronze et son SHA-256 ont été préservés; Silver a produit 26 064 lignes, 6 rejets et aucun doublon. Gold a produit 543 lignes quotidiennes et 3 synthèses, sans journée-région incomplète. Silver et Gold ont utilisé directement Onyxia S3; la validation indépendante Decimal a réussi. Les tests ont réussi (**12 passés en 3,02 s**). La prévision s’est exécutée; MAE hebdomadaire : 3 509,13 MWh; Ridge : 4 298,49 MWh (alpha 100).

Les captures historiques du 20 novembre sont [01–06](evidence/). Les captures de la validation finale sont [07](evidence/07_silver_s3.png), [07b](evidence/07b_silver_s3_files.png), [08](evidence/08_gold_s3.png), [09](evidence/09_s3_bucket.png), [10](evidence/10_validation.png), [11](evidence/11_tests.png) et [12](evidence/12_forecast_onyxia.png). Certaines sont recadrées et ne montrent pas toutes la date ni le namespace; voir le [registre détaillé des preuves](docs/TECHNICAL.md#preuves-dexécution).

Documentation : [guide de reproduction et notes techniques](docs/TECHNICAL.md) · [présentation académique](docs/PRESENTATION.md) · [rapport de prévision](reports/index.html).
