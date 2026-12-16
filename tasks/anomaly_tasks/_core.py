"""Cumulative anomaly of a time series against a historic reference (pandas only).

The reference window is [historical_start, analysis_start) and the analysis
window is [analysis_start, analysis_end). Both are start-inclusive and
end-exclusive, matching the Earth Engine date filters used by
``ecoscope.io.eetools.calculate_anomaly``. Each region is summed on its own; ``calculate_anomaly``
in eetools sums the whole table after sorting by date, which mixes regions when several are passed
in one call.

This module has no Earth Engine dependency. It works on any table with a time
column and a value column, so a series fetched in any way can use it.
"""

from typing import Literal

import numpy as np
import pandas as pd

BaselineUnit = Literal["overall", "month", "week", "day_of_year", "modis_16_day"]

_OUTPUT_COLUMNS = [
    "name",
    "time",
    "value",
    "reference",
    "difference",
    "cumulative_anomaly",
]


def grouping_key(times: pd.Series, unit: BaselineUnit) -> pd.Series:
    """Map datetimes to the key that images are compared on for a baseline unit."""
    dt = times.dt
    if unit == "overall":
        return pd.Series(0, index=times.index)
    if unit == "month":
        return dt.month
    if unit == "week":
        return dt.isocalendar().week.astype(int)
    if unit == "day_of_year":
        return dt.dayofyear
    if unit == "modis_16_day":
        return (dt.dayofyear - 1) // 16
    raise ValueError(f"Unknown baseline unit: {unit!r}")


def _days_covered(times: pd.Series) -> pd.Series:
    """Days each observation stands for: the gap to the next one.

    The last observation reuses the previous gap, or 1 day if it is alone.
    """
    gaps = times.shift(-1) - times
    days = gaps.dt.total_seconds() / 86400.0
    last_gap = days.iloc[-2] if len(days) > 1 else 1.0
    days.iloc[-1] = last_gap
    return days


def calculate_cumulative_anomaly(
    df: pd.DataFrame,
    value_col: str,
    time_col: str = "img_date",
    name_col: str = "name",
    historical_start: pd.Timestamp | str | None = None,
    analysis_start: pd.Timestamp | str | None = None,
    analysis_end: pd.Timestamp | str | None = None,
    baseline: BaselineUnit = "overall",
    weight_by_days: bool = False,
) -> pd.DataFrame:
    """Subtract a historic reference from each observation and add the differences up.

    Each region is handled on its own, so cumulative sums never mix regions.

    Parameters
    ----------
    df : table with one row per region and observation.
    value_col : column holding the value to take anomalies of.
    time_col, name_col : column holding timestamps, and the region name.
    historical_start, analysis_start, analysis_end : window edges. Reference is
        [historical_start, analysis_start), analysis is [analysis_start, analysis_end).
    baseline : "overall" uses one mean per region. Any other unit uses the mean of
        reference values that share the observation's month, week, day of year or
        MODIS 16-day period.
    weight_by_days : multiply each difference by the days that observation covers
        before summing, so daily and 16-day products accumulate at the same rate.

    Returns
    -------
    One row per region and analysis-period observation, sorted by region and time,
    with columns name, time, value, reference, difference, cumulative_anomaly.
    A missing value, or a baseline period with no reference observations, gives a
    NaN difference; the cumulative total carries forward unchanged over it.

    Raises
    ------
    ValueError if the reference window is empty for every region, or the windows
    are not in order.
    """
    if historical_start is None or analysis_start is None or analysis_end is None:
        raise ValueError(
            "historical_start, analysis_start and analysis_end are all required."
        )
    hist_start, start, end = (
        pd.Timestamp(x) for x in (historical_start, analysis_start, analysis_end)
    )
    tz = df[time_col].dt.tz

    def _match_tz(x: pd.Timestamp) -> pd.Timestamp:
        if tz is not None:
            return x.tz_localize(tz) if x.tzinfo is None else x.tz_convert(tz)
        return x.tz_convert("UTC").tz_localize(None) if x.tzinfo is not None else x

    hist_start, start, end = _match_tz(hist_start), _match_tz(start), _match_tz(end)
    if not hist_start < start < end:
        raise ValueError(
            "Windows must satisfy historical_start < analysis_start < analysis_end."
        )

    data = df[[name_col, time_col, value_col]].copy()
    data.columns = ["name", "time", "value"]
    data = data.sort_values(["name", "time"]).reset_index(drop=True)
    data["key"] = grouping_key(data["time"], baseline)

    ref = data[(data["time"] >= hist_start) & (data["time"] < start)].dropna(
        subset=["value"]
    )
    if ref.empty:
        raise ValueError("The reference window contains no observations.")
    ref_means = (
        ref.groupby(["name", "key"])["value"].mean().rename("reference").reset_index()
    )

    cur = data[(data["time"] >= start) & (data["time"] < end)].copy()
    cur = cur.merge(ref_means, on=["name", "key"], how="left")
    cur = cur.sort_values(["name", "time"]).reset_index(drop=True)
    cur["difference"] = cur["value"] - cur["reference"]

    if weight_by_days and not cur.empty:
        weights = cur.groupby("name")["time"].transform(_days_covered)
        cur["difference"] = cur["difference"] * weights

    cur["cumulative_anomaly"] = cur.groupby("name")["difference"].transform(
        lambda s: s.fillna(0.0).cumsum()
    )
    return cur[_OUTPUT_COLUMNS]
