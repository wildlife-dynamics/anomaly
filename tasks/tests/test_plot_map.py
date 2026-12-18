from datetime import date, timezone

import pandas as pd
import pytest
from anomaly_tasks import set_baseline_time_range
from anomaly_tasks._map import (
    check_map_baseline,
    group_times_by_key,
    legend_labels,
    symmetric_limits,
)
from anomaly_tasks._plot import anomaly_figure_spec, window_subtitle

UTC = timezone.utc


def _window():
    return set_baseline_time_range(
        historical_start=date(2000, 2, 1),
        current_start=date(2010, 1, 1),
        current_end=date(2023, 12, 31),
    )


def _df():
    t = pd.date_range("2010-01-01", periods=3, freq="16D", tz="UTC")
    return pd.DataFrame(
        {
            "name": ["b", "b", "b", "a", "a", "a"],
            "time": list(t[::-1]) + list(t),
            "cumulative_anomaly": [3.0, 2.0, 1.0, -1.0, 0.0, 1.0],
        }
    )


def test_subtitle_states_windows_and_reference():
    s = window_subtitle(_window(), "month")
    assert "Reference: 1 Feb 2000 to 31 Dec 2009" in s
    assert "Analysis: 1 Jan 2010 to 31 Dec 2023" in s
    assert "same month" in s


def test_subtitle_shows_the_chosen_days_exactly():
    w = set_baseline_time_range(
        historical_start=date(2025, 1, 1),
        current_start=date(2026, 1, 1),
        current_end=date(2026, 12, 11),
    )
    s = window_subtitle(w, "month")
    assert "Reference: 1 Jan 2025 to 31 Dec 2025" in s
    assert "Analysis: 1 Jan 2026 to 11 Dec 2026" in s


def test_subtitle_is_three_short_lines():
    lines = window_subtitle(_window(), "month").split("\n")
    assert [line.split(":")[0] for line in lines] == [
        "Reference",
        "Analysis",
        "Reference value",
    ]


def test_subtitle_says_when_data_stops_before_the_requested_end():
    w = set_baseline_time_range(
        historical_start=date(2025, 1, 1),
        current_start=date(2026, 1, 1),
        current_end=date(2026, 12, 11),
    )
    times = pd.to_datetime(["2026-01-01", "2026-11-30"], utc=True)
    s = window_subtitle(w, "month", times)
    assert (
        "Analysis: 1 Jan 2026 to 30 Nov 2026 (latest image; requested to 11 Dec 2026)"
        in s
    )


def test_chart_title_puts_each_subtitle_line_on_its_own_row():
    _, layout = anomaly_figure_spec(_df(), "T", "one\ntwo\nthree", "Y")
    text = layout["title"]["text"]
    assert text == "T<br><sup>one</sup><br><sup>two</sup><br><sup>three</sup>"
    assert layout["margin"]["t"] > 100


def test_one_trace_per_region_sorted_by_time():
    traces, layout = anomaly_figure_spec(_df(), "T", "sub", "Y")
    assert [t["name"] for t in traces] == ["a", "b"]
    b = traces[1]
    assert b["x"] == sorted(b["x"])
    assert b["y"] == [1.0, 2.0, 3.0]


def test_zero_line_and_titles_present():
    _, layout = anomaly_figure_spec(_df(), "T", "sub", "Y")
    zero = layout["shapes"][0]
    assert zero["y0"] == 0 and zero["y1"] == 0 and zero["xref"] == "paper"
    assert layout["title"]["text"] == "T<br><sup>sub</sup>"
    assert layout["yaxis"]["title"]["text"] == "Y"


def test_symmetric_limits_centre_on_zero():
    assert symmetric_limits(-2.0, 5.0) == (-5.0, 5.0)
    assert symmetric_limits(-7.0, 1.0) == (-7.0, 7.0)
    assert symmetric_limits(None, None) == (-1.0, 1.0)
    assert symmetric_limits(0.0, 0.0) == (-1.0, 1.0)


def test_legend_runs_from_minus_to_plus_limit_with_middle_zero():
    labels = legend_labels(4.0, ["a", "b", "c", "d", "e"])
    assert [lab for lab, _ in labels] == ["-4", "-2", "0", "2", "4"]
    assert [c for _, c in labels] == ["a", "b", "c", "d", "e"]


def test_map_baseline_check_names_supported_values():
    for unit in ("overall", "month", "week", "day_of_year", "modis_16_day"):
        check_map_baseline(unit)
    with pytest.raises(ValueError, match="overall"):
        check_map_baseline("decade")


def _ms(*days: str) -> list[int]:
    return [int(pd.Timestamp(d, tz="UTC").timestamp() * 1000) for d in days]


def test_map_groups_images_by_iso_week_like_the_chart():
    times = _ms("2024-01-01", "2024-01-07", "2024-01-08", "2024-12-30")
    groups = group_times_by_key(times, "week")
    assert groups[1] == [
        times[0],
        times[1],
        times[3],
    ]  # 30 Dec 2024 is ISO week 1 of 2025
    assert groups[2] == [times[2]]


def test_map_groups_images_by_day_of_year():
    times = _ms("2023-03-01", "2024-03-01", "2024-02-29")
    groups = group_times_by_key(times, "day_of_year")
    assert groups[60] == [times[2], times[0]] or groups[60] == [times[0], times[2]]
    assert groups[61] == [times[1]]


def test_map_groups_nothing_for_no_images():
    assert group_times_by_key([], "week") == {}


def test_geotiff_is_its_own_task():
    import inspect

    import anomaly_tasks
    from anomaly_tasks import create_anomaly_tile, export_anomaly_geotiff

    assert "export_anomaly_geotiff" in anomaly_tasks.__all__
    assert "root_path" not in inspect.signature(create_anomaly_tile).parameters
    assert "root_path" in inspect.signature(export_anomaly_geotiff).parameters
