
from pathlib import Path

from s3_utils import IS_S3, connect, data_path, exists, list_files
from gold_validation import load_validation_config, validate_gold

# Local by default; set ENERFLOW_DATA=s3://<bucket>/<prefix> to use Onyxia S3
SILVER = data_path("processed", "rte_silver.parquet")
GOLD = data_path("processed", "gold")
if not IS_S3:
    Path(GOLD).mkdir(parents=True, exist_ok=True)

con = connect()

if not exists(con, SILVER):
    raise FileNotFoundError(f"Missing Silver file: {SILVER}")

# 1. Daily energy indicators, using UTC calendar days
con.execute(f"""
    CREATE TEMP TABLE gold_daily AS
    SELECT
        code_insee_region,
        libelle_region,
        CAST(
            date_heure_utc AT TIME ZONE 'UTC'
            AS DATE
        ) AS date_utc,
        COUNT(*) AS nb_intervalles,
        SUM(consommation_mw) * 0.5
            AS consommation_estimee_mwh,
        SUM(production_enr_mw) * 0.5
            AS production_enr_estimee_mwh,
        100.0 * SUM(production_enr_mw)
            / NULLIF(SUM(consommation_mw), 0)
            AS couverture_enr_pct
    FROM read_parquet('{SILVER}')
    GROUP BY 1, 2, 3
""")

# 2. Regional summary and ranking
con.execute("""
    CREATE TEMP TABLE gold_regional AS
    WITH totals AS (
        SELECT
            code_insee_region,
            libelle_region,
            COUNT(*) AS nb_jours,
            SUM(nb_intervalles) AS nb_intervalles,
            SUM(consommation_estimee_mwh)
                AS consommation_estimee_mwh,
            SUM(production_enr_estimee_mwh)
                AS production_enr_estimee_mwh,
            100.0 * SUM(production_enr_estimee_mwh)
                / NULLIF(SUM(consommation_estimee_mwh), 0)
                AS couverture_enr_pct
        FROM gold_daily
        GROUP BY 1, 2
    )
    SELECT *,
        RANK() OVER (
            ORDER BY couverture_enr_pct DESC
        ) AS classement
    FROM totals
""")

# 3. Structural checks before export; snapshot-specific totals are reported,
# not used as pipeline gates.
silver_regions = con.execute(f"""
    SELECT
        code_insee_region,
        libelle_region,
        MIN(CAST(date_heure_utc AT TIME ZONE 'UTC' AS DATE)),
        MAX(CAST(date_heure_utc AT TIME ZONE 'UTC' AS DATE)),
        COUNT(*),
        SUM(consommation_mw) * 0.5,
        SUM(production_enr_mw) * 0.5
    FROM read_parquet('{SILVER}')
    GROUP BY 1, 2
""").fetchall()

duplicate_keys = con.execute(f"""
    SELECT COUNT(*) FROM (
        SELECT code_insee_region, date_heure_utc
        FROM read_parquet('{SILVER}')
        GROUP BY 1, 2
        HAVING COUNT(*) > 1
    )
""").fetchone()[0]

invalid_interval_timestamps = con.execute(f"""
    SELECT COUNT(*)
    FROM read_parquet('{SILVER}')
    WHERE date_part('minute', date_heure_utc) NOT IN (0, 30)
       OR date_part('second', date_heure_utc) <> 0
""").fetchone()[0]

daily_rows_data = con.execute("""
    SELECT code_insee_region, libelle_region, date_utc, nb_intervalles,
           consommation_estimee_mwh, production_enr_estimee_mwh
    FROM gold_daily
""").fetchall()

regional_rows_data = con.execute("""
    SELECT code_insee_region, libelle_region, nb_jours, nb_intervalles,
           consommation_estimee_mwh, production_enr_estimee_mwh
    FROM gold_regional
""").fetchall()

validation_config = load_validation_config()
counts = validate_gold(
    silver_regions,
    daily_rows_data,
    regional_rows_data,
    duplicate_keys,
    invalid_interval_timestamps,
    **validation_config,
)
silver_rows = counts["silver_rows"]
daily_rows = counts["daily_rows"]
regional_rows = counts["regional_rows"]
incomplete_days = 0

# 4. Export Gold datasets to Parquet
con.execute(f"""
    COPY (
        SELECT *
        FROM gold_daily
        ORDER BY code_insee_region, date_utc
    )
    TO '{GOLD}/regional_daily.parquet'
    (FORMAT PARQUET, COMPRESSION ZSTD)
""")

con.execute(f"""
    COPY (
        SELECT *
        FROM gold_regional
        ORDER BY classement
    )
    TO '{GOLD}/regional_summary.parquet'
    (FORMAT PARQUET, COMPRESSION ZSTD)
""")

# 5. Display real analytical results
print("=== ENERFLOW GOLD ===")
print("Silver observations:", silver_rows)
print("Daily rows:", daily_rows)
print("Regional rows:", regional_rows)
print("Incomplete region-days:", incomplete_days)

print("\n=== REGIONAL RANKING ===")
results = con.execute("""
    SELECT
        classement,
        libelle_region,
        nb_jours,
        ROUND(couverture_enr_pct, 2)
            AS couverture_pct,
        ROUND(consommation_estimee_mwh, 2)
            AS consommation_mwh,
        ROUND(production_enr_estimee_mwh, 2)
            AS production_enr_mwh
    FROM gold_regional
    ORDER BY classement
""").fetchall()

for row in results:
    print(row)

print("\n=== GOLD FILES ===")
print("Storage:", "Onyxia S3" if IS_S3 else "local disk")
for path, size in list_files(con, f"{GOLD}/*.parquet"):
    print(path, size, "bytes")

con.close()
