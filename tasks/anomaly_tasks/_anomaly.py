from datetime import date, datetime, timedelta, timezone
from typing import Annotated, cast

import pandas as pd
from ecoscope.platform.annotations import AnyDataFrame  # type: ignore[import-untyped]
from ecoscope.platform.tasks.filter._filter import (
    BaselineTimeRange,  # type: ignore[import-untyped]
)
from pydantic import Field
from wt_registry import register

from ._config import AnomalySettings
from ._core import calculate_cumulative_anomaly


def _midnight_utc(d: date) -> datetime:
    """Midnight UTC at the start of a calendar day. A datetime is reduced to its calendar day."""
    day = d.date() if isinstance(d, datetime) else d
    return datetime(day.year, day.month, day.day, tzinfo=timezone.utc)


@register(description="Choose the historic reference period and the period to analyze.")
def set_baseline_time_range(
    historical_start: Annotated[
        date, Field(description="First day of the historic reference period")
    ],
    current_start: Annotated[
        date,
        Field(
            description=(
                "First day of the analysis period. The reference period ends the day before, "
                "so no day is counted in both."
            )
        ),
    ],
    current_end: Annotated[
        date, Field(description="Last day of the analysis period, included")
    ],
) -> Annotated[
    BaselineTimeRange, Field(description="Historic reference and analysis periods")
]:
    """Build a BaselineTimeRange from calendar days.

    Every day runs from 00:00 UTC, which is when MODIS images are stamped, so a chosen day is the image
    of that day. The reference period runs from historical_start to the day before current_start; the
    analysis period runs from current_start to current_end, both included.
    """
    start, split, last = (
        _midnight_utc(x) for x in (historical_start, current_start, current_end)
    )
    if not start < split < last:
        raise ValueError(
            "Dates must be in order: historic start, then analysis start, then analysis end."
        )
    return BaselineTimeRange(
        historical_start=start,
        current_start=split,
        current_end=last + timedelta(days=1),
    )


@register()
def calculate_anomaly(
    df: Annotated[
        AnyDataFrame,
        Field(
            description="Time series with one row per region and observation.",
            exclude=True,
        ),
    ],
    baseline_time_range: Annotated[
        BaselineTimeRange,
        Field(
            description="Historic start, analysis start and analysis end.", exclude=True
        ),
    ],
    settings: Annotated[
        AnomalySettings,
        Field(
            description="Dataset and reference settings; the reference value comes from here.",
            exclude=True,
        ),
    ],
    value_column: Annotated[
        str, Field(description="Column holding the value to take anomalies of.")
    ] = "value",
    time_column: Annotated[
        str, Field(description="Column holding observation timestamps.")
    ] = "time",
    name_column: Annotated[
        str, Field(description="Column holding the region name.")
    ] = "name",
    weight_by_days: Annotated[
        bool,
        Field(
            title="Weight by Days Covered",
            description=(
                "Multiply each difference by the days that observation covers before adding up, so daily "
                "and 16-day products add up at the same rate."
            ),
        ),
    ] = False,
) -> AnyDataFrame:
    """Cumulative anomaly of a time series against a historic reference.

    The mean of the historic period is the reference. Each observation in the analysis period has
    its reference subtracted, and the differences are added up through time for each region. Above
    zero means higher than the reference; below zero means lower.

    Returns one row per region and observation with columns name, time, value, reference,
    difference and cumulative_anomaly. A missing value, or a baseline period with no historic
    observations, gives a missing difference and the running total carries on unchanged.
    """
    result = calculate_cumulative_anomaly(
        cast(pd.DataFrame, df),
        value_col=value_column,
        time_col=time_column,
        name_col=name_column,
        historical_start=baseline_time_range.historical_start,
        analysis_start=baseline_time_range.current_start,
        analysis_end=baseline_time_range.current_end,
        baseline=settings.baseline,
        weight_by_days=weight_by_days,
    )
    return cast(AnyDataFrame, result)
