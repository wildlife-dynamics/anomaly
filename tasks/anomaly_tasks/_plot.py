from typing import Annotated, Any

import pandas as pd
from ecoscope.platform.annotations import AnyDataFrame  # type: ignore[import-untyped]
from ecoscope.platform.tasks.filter._filter import (
    BaselineTimeRange,  # type: ignore[import-untyped]
)
from ecoscope.platform.tasks.results._ecoplot import (  # type: ignore[import-untyped]
    PlotlyJsonSpec,
    PlotOutputType,
    _render_figure,
)
from pydantic import Field
from wt_registry import register

from ._config import AnomalySettings

_BASELINE_TEXT = {
    "overall": "one mean over the whole historic period",
    "month": "historic mean of the same month",
    "week": "historic mean of the same week",
    "day_of_year": "historic mean of the same day of year",
    "modis_16_day": "historic mean of the same MODIS 16-day period",
}


def _utc(ts) -> pd.Timestamp:
    t = pd.Timestamp(ts)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def _first_day(ts) -> pd.Timestamp:
    """First daily image on or after the instant (images are stamped at 00:00 UTC)."""
    t = _utc(ts)
    day = t.normalize()
    return day if day == t else day + pd.Timedelta(days=1)


def _last_day_before(ts) -> pd.Timestamp:
    """Last daily image strictly before the instant."""
    return _first_day(ts) - pd.Timedelta(days=1)


def _fmt(ts: pd.Timestamp) -> str:
    return f"{ts.day} {ts.strftime('%b %Y')}"


def window_subtitle(
    baseline_time_range: BaselineTimeRange, baseline: str, data_times=None
) -> str:
    """Three lines (separated by newlines): reference window, analysis period, how the reference is built.

    Dates are the days of imagery that fall inside each window, so a window that starts at midnight in
    Nairobi (21:00 UTC the day before) is shown from the Nairobi date. If the data stops before the
    requested end, the line says so.
    """
    ref_start = _first_day(baseline_time_range.historical_start)
    ref_end = _last_day_before(baseline_time_range.current_start)
    an_start = _first_day(baseline_time_range.current_start)
    an_end = _last_day_before(baseline_time_range.current_end)

    analysis = f"{_fmt(an_start)} to {_fmt(an_end)}"
    if data_times is not None and len(data_times):
        latest = _utc(max(data_times)).normalize()
        if latest < an_end:
            analysis = f"{_fmt(an_start)} to {_fmt(latest)} (latest image; requested to {_fmt(an_end)})"
    return "\n".join(
        [
            f"Reference: {_fmt(ref_start)} to {_fmt(ref_end)}",
            f"Analysis: {analysis}",
            f"Reference value: {_BASELINE_TEXT.get(baseline, baseline)}",
        ]
    )


def anomaly_figure_spec(
    df: pd.DataFrame, title: str, subtitle: str, y_title: str
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Traces (one line per region) and layout (title, subtitle, zero line) for the anomaly chart."""
    traces = []
    for name, grp in df.sort_values("time").groupby("name", sort=True):
        traces.append(
            {
                "type": "scatter",
                "mode": "lines",
                "name": str(name),
                "x": list(grp["time"]),
                "y": list(grp["cumulative_anomaly"]),
            }
        )
    lines = [line for line in subtitle.split("\n") if line]
    layout: dict[str, Any] = {
        # One <sup> line per row, so no line is wider than the chart and gets cropped.
        "title": {
            "text": title + "".join(f"<br><sup>{line}</sup>" for line in lines),
            "x": 0.02,
            "xanchor": "left",
            "y": 0.97,
            "yanchor": "top",
            "yref": "container",
        },
        "margin": {"t": 70 + 20 * len(lines)},
        "yaxis": {"title": {"text": y_title}, "zeroline": False},
        "xaxis": {"title": {"text": "Date"}},
        "shapes": [
            {
                "type": "line",
                "xref": "paper",
                "x0": 0,
                "x1": 1,
                "yref": "y",
                "y0": 0,
                "y1": 0,
                "line": {"color": "black", "width": 1, "dash": "dash"},
            }
        ],
        "showlegend": True,
    }
    return traces, layout


@register()
def draw_anomaly_chart(
    dataframe: Annotated[
        AnyDataFrame,
        Field(
            description="Output of calculate_anomaly: name, time and cumulative_anomaly columns.",
            exclude=True,
        ),
    ],
    baseline_time_range: Annotated[
        BaselineTimeRange,
        Field(
            description="The reference and analysis windows, printed under the title.",
            exclude=True,
        ),
    ],
    settings: Annotated[
        AnomalySettings,
        Field(
            description="Dataset and reference settings; the reference value is printed under the title.",
            exclude=True,
        ),
    ],
    title: Annotated[str, Field(description="Chart title.")] = "Cumulative Anomaly",
    y_axis_title: Annotated[
        str, Field(description="Title of the vertical axis.")
    ] = "Cumulative anomaly",
    output_type: Annotated[
        PlotOutputType,
        Field(
            description="Whether to return rendered HTML or a Plotly figure JSON spec."
        ),
    ] = "html",
) -> Annotated[str | PlotlyJsonSpec, Field()]:
    """Line chart of the cumulative anomaly, one line per region, around a dashed zero line.

    The reference window, the analysis period and how the reference was built are printed under the
    title, so the chart can be read on its own.
    """
    import plotly.graph_objects as go

    times = dataframe["time"] if "time" in dataframe.columns else None  # type: ignore[attr-defined]
    traces, layout = anomaly_figure_spec(
        dataframe,  # type: ignore[arg-type]
        title,
        window_subtitle(baseline_time_range, settings.baseline, times),
        y_axis_title,
    )
    fig = go.Figure(data=traces, layout=layout)
    return _render_figure(fig, output_type, None)
