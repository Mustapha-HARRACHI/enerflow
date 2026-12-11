"""Structural quality checks for Silver-to-Gold aggregation."""

from __future__ import annotations

from datetime import date, timedelta
import json
from math import isclose
from pathlib import Path
from typing import Iterable


EXPECTED_REGIONS = {
    "32": "Hauts-de-France",
    "53": "Bretagne",
    "76": "Occitanie",
}
EXPECTED_START = date(2025, 1, 1)
EXPECTED_END = date(2025, 6, 30)
INTERVALS_PER_DAY = 48
TOTAL_TOLERANCE_MWH = 0.001
DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "config" / "pipeline.json"


def load_validation_config(path: Path = DEFAULT_CONFIG) -> dict:
    """Load the Gold validation policy; defaults stay strict for the snapshot."""
    data = json.loads(path.read_text(encoding="utf-8"))["gold_validation"]
    regions = data["expected_regions"]
    if not isinstance(regions, dict) or not regions:
        raise ValueError("gold_validation.expected_regions must be a non-empty object")
    intervals_per_day = int(data["intervals_per_day"])
    if intervals_per_day <= 0:
        raise ValueError("gold_validation.intervals_per_day must be positive")
    start_date = date.fromisoformat(data["start_date"])
    end_date = date.fromisoformat(data["end_date"])
    if start_date > end_date:
        raise ValueError("gold_validation.start_date must be on or before end_date")
    return {
        "expected_regions": {str(code): str(name) for code, name in regions.items()},
        "start_date": start_date,
        "end_date": end_date,
        "intervals_per_day": intervals_per_day,
    }


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _same_total(left: float, right: float) -> bool:
    return isclose(left, right, rel_tol=0.0, abs_tol=TOTAL_TOLERANCE_MWH)


def validate_gold(
    silver_regions: Iterable[tuple],
    daily_rows: Iterable[tuple],
    regional_rows: Iterable[tuple],
    duplicate_keys: int,
    invalid_interval_timestamps: int = 0,
    *,
    expected_regions: dict[str, str] = EXPECTED_REGIONS,
    start_date: date = EXPECTED_START,
    end_date: date = EXPECTED_END,
    intervals_per_day: int = INTERVALS_PER_DAY,
) -> dict[str, int]:
    """Validate Silver coverage, Gold completeness, and total conservation.

    ``silver_regions`` rows are (code, name, first_day, last_day, intervals,
    consumption_mwh, renewable_mwh). ``daily_rows`` rows are (code, name,
    day, intervals, consumption_mwh, renewable_mwh). ``regional_rows`` rows
    are (code, name, days, intervals, consumption_mwh, renewable_mwh).
    """
    silver_regions = list(silver_regions)
    daily_rows = list(daily_rows)
    regional_rows = list(regional_rows)
    expected_days = (end_date - start_date).days + 1
    expected_daily_rows = len(expected_regions) * expected_days

    _require(start_date <= end_date, "Invalid expected date range")
    _require(duplicate_keys == 0, f"Duplicate Silver region/timestamp keys: {duplicate_keys}")
    _require(invalid_interval_timestamps == 0,
             f"Silver timestamps are not aligned to half-hour intervals: {invalid_interval_timestamps}")

    silver_by_code = {row[0]: row for row in silver_regions}
    _require(len(silver_by_code) == len(silver_regions), "Duplicate Silver region summaries")
    _require(set(silver_by_code) == set(expected_regions),
             f"Unexpected Silver region codes: {sorted(silver_by_code)}")

    daily_by_region: dict[str, list[tuple]] = {code: [] for code in expected_regions}
    seen_days: set[tuple[str, date]] = set()
    for row in daily_rows:
        code, name, day, intervals, consumption, renewable = row
        _require(code in expected_regions, f"Unexpected Gold region code: {code}")
        _require(name == expected_regions[code], f"Region name/code mismatch: {code}/{name}")
        _require(start_date <= day <= end_date, f"Gold date outside expected range: {day}")
        _require(intervals == intervals_per_day,
                 f"Incomplete region-day for {name} on {day}: {intervals} intervals")
        _require(consumption > 0, f"Non-positive consumption for {name} on {day}")
        key = (code, day)
        _require(key not in seen_days, f"Duplicate Gold region-day: {key}")
        seen_days.add(key)
        daily_by_region[code].append(row)

    _require(len(daily_rows) == expected_daily_rows,
             f"Expected {expected_daily_rows} Gold region-days, found {len(daily_rows)}")

    regional_by_code = {row[0]: row for row in regional_rows}
    _require(len(regional_by_code) == len(regional_rows), "Duplicate Gold regional summaries")
    _require(set(regional_by_code) == set(expected_regions),
             f"Unexpected Gold summary region codes: {sorted(regional_by_code)}")

    for code, name in expected_regions.items():
        silver = silver_by_code[code]
        _, silver_name, first_day, last_day, silver_intervals, silver_consumption, silver_renewable = silver
        _require(silver_name == name, f"Silver region name/code mismatch: {code}/{silver_name}")
        _require(first_day == start_date and last_day == end_date,
                 f"Unexpected Silver date range for {name}: {first_day} to {last_day}")
        _require(silver_intervals == expected_days * intervals_per_day,
                 f"Unexpected Silver interval count for {name}: {silver_intervals}")

        region_daily = sorted(daily_by_region[code], key=lambda row: row[2])
        dates = [row[2] for row in region_daily]
        expected_dates = [start_date + timedelta(days=offset) for offset in range(expected_days)]
        _require(dates == expected_dates, f"Missing or out-of-order Gold day for {name}")
        daily_consumption = sum(row[4] for row in region_daily)
        daily_renewable = sum(row[5] for row in region_daily)
        _require(_same_total(daily_consumption, silver_consumption),
                 f"Consumption total not conserved for {name}: Silver={silver_consumption}, Gold={daily_consumption}")
        _require(_same_total(daily_renewable, silver_renewable),
                 f"Renewable total not conserved for {name}: Silver={silver_renewable}, Gold={daily_renewable}")

        summary = regional_by_code[code]
        _, summary_name, summary_days, summary_intervals, summary_consumption, summary_renewable = summary
        _require(summary_name == name, f"Gold summary region name/code mismatch: {code}/{summary_name}")
        _require(summary_days == expected_days, f"Unexpected Gold day count for {name}: {summary_days}")
        _require(summary_intervals == expected_days * intervals_per_day,
                 f"Unexpected Gold summary interval count for {name}: {summary_intervals}")
        _require(_same_total(summary_consumption, silver_consumption),
                 f"Regional consumption total not conserved for {name}")
        _require(_same_total(summary_renewable, silver_renewable),
                 f"Regional renewable total not conserved for {name}")

    return {"silver_rows": sum(row[4] for row in silver_regions),
            "daily_rows": len(daily_rows), "regional_rows": len(regional_rows)}
