from datetime import date, datetime, timezone

import pandas as pd
import pytest
from anomaly_tasks import (
    AnomalySettings,
    calculate_anomaly,
    set_anomaly_settings,
    set_baseline_time_range,
)

UTC = timezone.utc


def _frame():
    t = pd.date_range(
        "2020-01-01", "2022-01-01", freq="16D", inclusive="left", tz="UTC"
    )
    rows = []
    for name, lift in (("north", 0.0), ("south", 0.1)):
        for ts in t:
            rows.append(
                {
                    "name": name,
                    "time": ts,
                    "value": 0.5
                    + (lift if ts >= pd.Timestamp("2021-01-01", tz="UTC") else 0),
                }
            )
    return pd.DataFrame(rows)


def _window():
    return set_baseline_time_range(
        historical_start=date(2020, 1, 1),
        current_start=date(2021, 1, 1),
        current_end=date(2021, 12, 31),
    )


def test_regions_are_summed_separately():
    out = calculate_anomaly(_frame(), _window(), AnomalySettings(baseline="overall"))
    north = out[out["name"] == "north"]
    south = out[out["name"] == "south"]
    assert north["cumulative_anomaly"].abs().max() == pytest.approx(0)
    assert south["cumulative_anomaly"].iloc[-1] == pytest.approx(0.1 * len(south))
    assert list(out.columns) == [
        "name",
        "time",
        "value",
        "reference",
        "difference",
        "cumulative_anomaly",
    ]


def test_default_baseline_is_month():
    out = calculate_anomaly(_frame(), _window(), AnomalySettings())
    assert out["difference"].notna().any()


def test_days_start_at_midnight_utc_and_the_last_day_is_included():
    w = set_baseline_time_range(
        historical_start=date(2020, 1, 1),
        current_start=date(2021, 1, 1),
        current_end=date(2021, 12, 31),
    )
    assert w.historical_start == datetime(2020, 1, 1, tzinfo=UTC)
    assert w.current_start == datetime(2021, 1, 1, tzinfo=UTC)
    assert w.current_end == datetime(2022, 1, 1, tzinfo=UTC)


def test_dates_out_of_order_rejected():
    with pytest.raises(ValueError, match="in order"):
        set_baseline_time_range(
            historical_start=date(2023, 1, 1),
            current_start=date(2015, 1, 1),
            current_end=date(2024, 1, 1),
        )


def test_settings_task_returns_resolved_settings():
    s = set_anomaly_settings(
        collection="MODIS/061/MYD13A1", band="NDVI", mask_water=True, baseline="overall"
    )
    assert s.resolved() == ("MODIS/061/MYD13A1", "NDVI", 0.0001)
    assert s.baseline == "overall"
    assert s.mask_water is True


def test_settings_task_rejects_band_from_another_collection():
    with pytest.raises(ValueError, match="not in"):
        set_anomaly_settings(collection="MODIS/061/MOD11A1", band="NDVI")


def test_settings_defaults_are_albedo_without_mask():
    s = set_anomaly_settings()
    assert s.resolved() == ("MODIS/061/MCD43A3", "Albedo_BSA_vis", 0.001)
    assert s.mask_water is False
