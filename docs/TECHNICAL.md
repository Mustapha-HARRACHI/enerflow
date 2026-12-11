# EnerFlow — Notes techniques et reproduction

**ECE Paris · 2026–2027 · ING4 — Data & IA · Framework Big Data · Groupe 5**<br>
**Auteurs : Mustapha HARRACHI et Eddy ENG-LLORET**

Question de recherche : « Quelle part de la consommation électrique de trois régions est couverte par leur production renouvelable au premier semestre 2025, et comment produire ces résultats de manière reproductible et vérifiable ? »

## Données et provenance

La source est l’export CSV du jeu RTE éCO2mix régional consolidé et définitif sur [ODRÉ](https://odre.opendatasoft.com/explore/dataset/eco2mix-regional-cons-def/), sous Licence Ouverte 2.0. La requête de `src/01_extract_rte.py` sélectionne les champs régionaux, l’horodatage, la consommation, les productions éolienne, solaire, hydraulique et bioénergies, ainsi que les échanges physiques, pour trois régions du 1er janvier au 30 juin 2025.

L’instantané original a été acquis le **20 novembre 2026**; il compte 26 070 lignes, 11 colonnes et 2 138 478 octets. Son SHA-256 est `631b87cc0c89a6724ba4b523306bbfdcbe32725b06905167415589ef16237109`. Un téléchargement ultérieur du 22 novembre 2026 avait le même multiensemble de lignes, mais une empreinte différente en raison de l’ordre d’export. Le hash identifie l’instantané original; il n’est pas exigé des téléchargements suivants. Le brut et les sorties locales sont ignorés par Git via `.gitignore`.

Les mesures sont en MW à pas de 30 minutes. Silver rejette les six lignes correspondant aux heures locales 02:00 et 02:30 qui n’existent pas le 30 mars 2025. Les 26 064 autres lignes ont des identifiants, horodatages et valeurs contrôlés; les clés région/horodatage doivent être uniques. Le rapport qualité est écrit dans `data/processed/silver_quality.json` et, en mode S3, dans l’objet configuré.

## Couches de données et contrôles

- **Bronze :** `data/raw/rte_energy.csv`, CSV brut téléchargé depuis l’API officielle. L’étape de dépôt sur S3 est explicite et séparée.
- **Silver :** `processed/rte_silver.parquet`, `processed/silver_rejected.csv` et `processed/silver_quality.json` sous la racine `ENERFLOW_DATA`. Les mesures sont typées; les lignes invalides sont exclues de Silver et conservées dans le rejet.
- **Gold :** `processed/gold/regional_daily.parquet` et `processed/gold/regional_summary.parquet`. Les groupes sont formés par région et date UTC; l’énergie est estimée par `somme(MW) × 0,5 h`.

`config/pipeline.json` configure les régions (code et nom), la date de début, la date de fin et le nombre d’intervalles quotidiens attendu par la validation Gold. Les valeurs par défaut correspondent strictement à l’instantané original. Pour une extension, mettez à jour ce fichier et la sélection de données de `src/01_extract_rte.py` de façon cohérente. Gold vérifie l’unicité des clés Silver, l’alignement sur une grille de 30 minutes, la présence de chaque journée, les intervalles attendus et la conservation des totaux de consommation et production de Silver vers Gold. Les comptes 26 070 / 26 064 / 543 / 3 sont vérifiés par un test de régression de l’instantané, pas par des assertions bloquantes dans Gold.

Le validateur indépendant `src/04_validate_independent.py` recalcule les totaux depuis Bronze avec Python `Decimal`, puis compare le résultat au résumé Gold. Le contrôle indépendant est local et lit `data/raw/` ainsi que `data/processed/gold/`.

Résultats de l’instantané : 26 070 lignes Bronze, 26 064 Silver, 6 rejets, 543 lignes quotidiennes Gold et 3 synthèses. La couverture renouvelable agrégée est de 64,10 % en Occitanie, 27,42 % dans les Hauts-de-France et 25,49 % en Bretagne. Le ratio n’est pas une attribution physique de l’énergie consommée.

## Exécution locale et Onyxia S3

Prérequis : Python 3.12; `requirements.txt` épingle les dépendances, dont DuckDB, pytest, NumPy, scikit-learn et Matplotlib. Le parcours local ne requiert ni AWS CLI ni identifiants S3. Le parcours hybride requiert AWS CLI v2; vérifiez `aws --version`. Si AWS CLI manque dans le service Linux Onyxia, l’installateur utilisateur officiel est documenté dans le [guide AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) et peut être lancé avec :

```bash
curl -fsSL https://awscli.amazonaws.com/v2/install.sh | bash
export PATH="$HOME/.local/bin:$PATH"
aws --version
```

```bash
git clone https://github.com/Mustapha-HARRACHI/enerflow.git
cd enerflow
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python src/01_extract_rte.py
```

### Parcours entièrement local

Sans variable `ENERFLOW_DATA`, les scripts Silver et Gold utilisent `data/` :

```bash
unset ENERFLOW_DATA
python src/02_build_silver.py
python src/03_build_gold.py
python src/04_validate_independent.py
python src/05_benchmark_formats.py
python -m pytest -q
python src/06_forecast.py evaluate
python src/06_forecast.py predict --region Bretagne --date 2025-06-15
```

### Parcours hybride avec Onyxia

Dans Onyxia, configurez le profil `default` dans `~/.aws/credentials` avec le bloc de connexion fourni par **Mon compte → Connexion au stockage**. Le code Python lit le profil nommé par `AWS_PROFILE` (par défaut `default`) dans ce fichier; seulement si ce profil n’existe pas, il utilise `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` et `AWS_SESSION_TOKEN` de l’environnement. L’AWS CLI, lui, donne priorité aux variables d’environnement sur le profil et peut aussi être dirigé vers un autre fichier par `AWS_SHARED_CREDENTIALS_FILE`, variable que Python n’utilise pas. Pour éviter qu’il utilise des clés différentes de DuckDB, utilisez le fichier `default` et effacez les variables de clés et `AWS_SHARED_CREDENTIALS_FILE` avant l’exécution. Voir la documentation AWS sur la [priorité des paramètres](https://docs.aws.amazon.com/cli/latest/userguide/cli-chap-configure.html).

Remplacez le bucket d’exemple par un bucket autorisé pour votre compte :

```bash
export AWS_S3_ENDPOINT=https://s3.seaweedfs.adm.adaltas.cloud
export ENERFLOW_DATA=s3://VOTRE_BUCKET/enerflow  # remplacez VOTRE_BUCKET
export AWS_PROFILE=default
export AWS_DEFAULT_REGION=us-east-1
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN AWS_SHARED_CREDENTIALS_FILE
aws --endpoint-url "$AWS_S3_ENDPOINT" --region "$AWS_DEFAULT_REGION" s3 cp data/raw/rte_energy.csv "$ENERFLOW_DATA/raw/rte_energy.csv"
python src/02_build_silver.py
aws --endpoint-url "$AWS_S3_ENDPOINT" --region "$AWS_DEFAULT_REGION" s3 ls "$ENERFLOW_DATA/processed/"
python src/03_build_gold.py
aws --endpoint-url "$AWS_S3_ENDPOINT" --region "$AWS_DEFAULT_REGION" s3 ls --recursive "$ENERFLOW_DATA/"
aws --endpoint-url "$AWS_S3_ENDPOINT" --region "$AWS_DEFAULT_REGION" s3 sync "$ENERFLOW_DATA/" data/
python src/04_validate_independent.py
python src/05_benchmark_formats.py
python -m pytest -q
python src/06_forecast.py evaluate
python src/06_forecast.py predict --region Bretagne --date 2025-06-15
```

La limite est nette : l’extraction écrit Bronze localement; Silver et Gold utilisent directement S3 si `ENERFLOW_DATA=s3://…`; `aws s3 sync` récupère ensuite le préfixe pour la validation indépendante, le benchmark, les tests et la prévision. Le test et le benchmark ne requièrent pas d’identifiants. Le workflow GitHub Actions utilise le parcours local, télécharge les données publiques, lance transformations, validation, tests et prévision. Il ne valide pas l’accès au bucket Onyxia. `AWS_S3_ENDPOINT` est lu par DuckDB; AWS CLI reçoit le même endpoint par `--endpoint-url`. Sans cette option, AWS CLI utiliserait ses endpoints AWS par défaut.

## Benchmark CSV/Parquet

`src/05_benchmark_formats.py` compare les mêmes agrégations et vérifie leur équivalence avant de mesurer taille et temps médian. Il écrit `data/processed/benchmark/format_benchmark.json`. Les temps dépendent du matériel et de l’environnement.

La capture historique `evidence/05_format_benchmark.png` rapporte une mesure sur Onyxia du 20 novembre 2026 : CSV 284,956 ms, Parquet 4,032 ms, soit 70,68× dans cette exécution. Le benchmark local exécuté pour cette finalisation a aussi vérifié l’équivalence sur 26 064 lignes; il a mesuré CSV 145,653 ms et Parquet 4,037 ms (36,08×), avec des tailles de 2 517 802 et 338 881 octets. Ces mesures matérielles restent distinctes et ne remplacent pas la capture historique Onyxia.

## Extension de prévision

La prévision est secondaire au pipeline de données. `src/forecasting.py` construit des caractéristiques causales pour la demande journalière en MWh : retards J-1, J-2, J-7 et J-14, moyennes mobiles sur 7 et 14 jours, calendrier et indicateurs de région. La référence prédit la demande du même jour de la semaine précédente. La sélection de `alpha` Ridge se fait sur mai; le modèle est réentraîné jusqu’au 31 mai puis évalué sur juin, laissé hors sélection.

| Partition | Période cible | Région-jours |
|---|---|---:|
| Entraînement | 15 janvier–30 avril 2025 | 318 |
| Validation | 1–31 mai 2025 | 93 |
| Test | 1–30 juin 2025 | 90 |

Chaque prévision de juin utilise les vraies observations jusqu’à la veille : il s’agit d’une suite de prévisions rétrospectives à un jour, pas d’une projection récursive à 30 jours. En juin, la MAE de la référence est 3 509,13 MWh; celle de Ridge est 4 298,49 MWh. Les sorties versionnées sont `reports/metrics.json`, `reports/test_predictions.csv`, `reports/test_forecasts.png` et `reports/index.html`. La commande `predict` illustre une ligne de test déjà évaluée; elle ne sert pas de prévision future.

## Preuves d’exécution

Les captures `evidence/01_s3_bronze.png` à `06_s3_processed.png` sont conservées et ne montrent pas de clé ou jeton secret. Elles ont été prises sur Onyxia le 20 novembre 2026. Certaines montrent l’ancienne disposition de préfixes `bronze/`, `silver/`, `gold/`; le code actuel utilise sous `ENERFLOW_DATA` `raw/` et `processed/`. Ces captures documentent des exécutions antérieures et ne doivent pas être présentées comme preuve que les chemins actuels ont été rejoués. Aucun fichier 07 à 12 n’a été trouvé dans les branches, l’historique Git ou les répertoires projet examinés.

Pour les preuves actuelles, capturez manuellement l’écran du terminal Onyxia après chaque étape ci-dessous. Le nom indique le fichier à enregistrer dans `evidence/`. Gardez visibles la commande, la date et le résultat; ne montrez jamais `~/.aws/credentials`, de variables de clés ni de jetons. Ces commandes produisent les résultats à capturer; elles ne créent pas elles-mêmes de captures d’écran.

| Fichier | Étape à capturer |
|---|---|
| `07_silver_s3.png` | Exécution de Silver sur S3 et liste de ses objets. |
| `08_gold_s3.png` | Exécution de Gold sur S3 et liste des Parquet Gold. |
| `09_s3_bucket.png` | Liste récursive finale du préfixe S3. |
| `10_validation.png` | Validation indépendante après synchronisation locale. |
| `11_tests.png` | Sortie complète de pytest. |
| `12_forecast_onyxia.png` | Évaluation et exemple de prévision exécutés dans le terminal Onyxia après synchronisation locale. |
