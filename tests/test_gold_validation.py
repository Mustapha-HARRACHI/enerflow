"""Structural regression tests for Gold quality checks."""

from datetime import date
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from gold_validation import load_validation_config, validate_gold


DAY = date(2025, 1, 1)
REGIONS = {"01": "Région test"}


def valid_inputs():
    silver = [("01", "Région test", DAY, DAY, 2, 30.0, 10.0)]
    daily = [("01", "Région test", DAY, 2, 30.0, 10.0)]
    regional = [("01", "Région test", 1, 2, 30.0, 10.0)]
    return silver, daily, regional


def validate(silver, daily, regional, duplicate_keys=0, invalid_intervals=0):
    return validate_gold(
        silver,
        daily,
        regional,
        duplicate_keys,
        invalid_intervals,
        expected_regions=REGIONS,
        start_date=DAY,
        end_date=DAY,
        intervals_per_day=2,
    )


def test_valid_one_day_pipeline_passes_and_reports_counts():
    assert validate(*valid_inputs()) == {
        "silver_rows": 2,
        "daily_rows": 1,
        "regional_rows": 1,
    }


def test_default_config_keeps_original_snapshot_expectations():
    config = load_validation_config()
    assert config == {
        "expected_regions": {
            "32": "Hauts-de-France",
            "53": "Bretagne",
            "76": "Occitanie",
        },
        "start_date": date(2025, 1, 1),
        "end_date": date(2025, 6, 30),
        "intervals_per_day": 48,
    }


def test_validation_dates_and_regions_are_configurable(tmp_path):
    config_path = tmp_path / "pipeline.json"
    config_path.write_text(json.dumps({
        "gold_validation": {
            "expected_regions": {"01": "Région test"},
            "start_date": "2025-01-01",
            "end_date": "2025-01-01",
            "intervals_per_day": 2,
        }
    }), encoding="utf-8")
    assert load_validation_config(config_path) == {
        "expected_regions": REGIONS,
        "start_date": DAY,
        "end_date": DAY,
        "intervals_per_day": 2,
    }


def test_unexpected_region_fails():
    silver, daily, regional = valid_inputs()
    with pytest.raises(ValueError, match="Unexpected Silver region codes"):
        validate([("02", *silver[0][1:])], daily, regional)


def test_incomplete_day_fails():
    silver, daily, regional = valid_inputs()
    daily[0] = (*daily[0][:3], 1, *daily[0][4:])
    with pytest.raises(ValueError, match="Incomplete region-day"):
        validate(silver, daily, regional)


def test_duplicate_silver_keys_fail():
    with pytest.raises(ValueError, match="Duplicate Silver"):
        validate(*valid_inputs(), duplicate_keys=1)


def test_off_grid_silver_timestamp_fails():
    with pytest.raises(ValueError, match="not aligned to half-hour intervals"):
        validate(*valid_inputs(), invalid_intervals=1)


def test_silver_to_gold_total_must_be_conserved():
    silver, daily, regional = valid_inputs()
    regional[0] = (*regional[0][:4], 31.0, regional[0][5])
    with pytest.raises(ValueError, match="Regional consumption total not conserved"):
        validate(silver, daily, regional)


def test_unexpected_date_fails():
    silver, daily, regional = valid_inputs()
    other_day = date(2025, 1, 2)
    silver[0] = (*silver[0][:2], other_day, other_day, *silver[0][4:])
    with pytest.raises(ValueError, match="Unexpected Silver date range"):
        validate(silver, daily, regional)
