import hashlib
from typing import Annotated

import pandas as pd
from ecoscope.platform.annotations import (  # type: ignore[import-untyped]
    AdvancedField,
    AnyGeoDataFrame,
)
from ecoscope.platform.connections import (
    EarthEngineClient,  # type: ignore[import-untyped]
)
from ecoscope.platform.serde import _persist_bytes  # type: ignore[import-untyped]
from ecoscope.platform.tasks.filter._filter import (
    BaselineTimeRange,  # type: ignore[import-untyped]
)
from ecoscope.platform.tasks.results._pydeck import (  # type: ignore[import-untyped]
    BitmapLayerDefinition,
    LegendSegment,
    LegendValue,
)
from pydantic import Field
from pydantic.json_schema import SkipJsonSchema
from wt_registry import register

from ._collection import build_collection
from ._config import AnomalySettings
from ._core import grouping_key

# red (below the reference) through yellow (at the reference) to green (above it)
DEFAULT_PALETTE = [
    "#d73027",
    "#fc8d59",
    "#fee08b",
    "#ffffbf",
    "#d9ef8b",
    "#91cf60",
    "#1a9850",
]

_MAP_BASELINES = ("overall", "month", "week", "day_of_year", "modis_16_day")

# Week and day of year are grouped from the image dates (ISO weeks, as in the chart), so the map
# and the chart always agree on which historic images make up a reference.
_GROUPED_ON_CLIENT = ("week", "day_of_year")


def check_map_baseline(baseline: str) -> None:
    """The per-pixel map supports fewer reference types than the chart; say so clearly."""
    if baseline not in _MAP_BASELINES:
        raise ValueError(
            f"The anomaly map supports reference values {list(_MAP_BASELINES)}, not {baseline!r}. "
            "Choose one of those, or turn the map off."
        )


def symmetric_limits(vmin: float | None, vmax: float | None) -> tuple[float, float]:
    """Colour limits centred on zero, so equal departures get equal colours."""
    values = [abs(v) for v in (vmin, vmax) if v is not None]
    limit = max(values) if values else 1.0
    if limit == 0:
        limit = 1.0
    return -limit, limit


def legend_labels(limit: float, palette: list[str]) -> list[tuple[str, str]]:
    """(label, colour) pairs from -limit to +limit, one per palette colour."""
    n = len(palette)
    if n == 1:
        return [("0", palette[0])]
    lo = -limit
    return [
        (f"{lo + 2 * limit * i / (n - 1):.3g}", colour)
        for i, colour in enumerate(palette)
    ]


def group_times_by_key(times_ms: list[int], unit: str) -> dict[int, list[int]]:
    """Image timestamps (ms since epoch) grouped by the reference key of a baseline unit."""
    if not times_ms:
        return {}
    stamps = pd.Series(pd.to_datetime(times_ms, unit="ms", utc=True))
    keys = grouping_key(stamps, unit)  # type: ignore[arg-type]
    groups: dict[int, list[int]] = {}
    for key, ms in zip(keys, times_ms):
        groups.setdefault(int(key), []).append(int(ms))
    return groups


def _grouped_cumulative(ee, historic, current, unit):  # noqa: ANN001, ANN202
    """Per-pixel cumulative anomaly with one reference per week or day of year.

    For each group the analysis images are summed and the group's reference, times the number of
    images, is taken off. Groups with no historic image (for example week 53, or 29 February when
    the reference years have none) add nothing, as in the chart.
    """
    hist = group_times_by_key(
        historic.aggregate_array("system:time_start").getInfo(), unit
    )
    now = group_times_by_key(
        current.aggregate_array("system:time_start").getInfo(), unit
    )
    parts = []
    for key, current_times in now.items():
        historic_times = hist.get(key)
        if not historic_times:
            continue
        reference = historic.filter(
            ee.Filter.inList("system:time_start", historic_times)
        ).mean()
        total = current.filter(
            ee.Filter.inList("system:time_start", current_times)
        ).sum()
        parts.append(total.subtract(reference.multiply(len(current_times))))
    if not parts:
        raise ValueError(
            "No analysis image has a matching image in the reference period for this reference value."
        )
    return ee.ImageCollection.fromImages(parts).sum()


def _cumulative_image(ee, roi, baseline_time_range, settings):  # noqa: ANN001, ANN202
    """Cumulative anomaly image clipped to the region, with the region as an Earth Engine geometry and a GeoDataFrame."""
    baseline = settings.baseline
    check_map_baseline(baseline)
    _, _, factor = settings.resolved()

    roi_gdf = roi.to_crs("EPSG:4326")  # type: ignore[operator]
    ee_geometry = ee.Geometry(roi_gdf.dissolve().geometry.iloc[0].__geo_interface__)

    hs = baseline_time_range.historical_start.isoformat()
    cs = baseline_time_range.current_start.isoformat()
    ce = baseline_time_range.current_end.isoformat()
    base = build_collection(ee, settings)
    historic = base.filterDate(hs, cs)
    current = base.filterDate(cs, ce)

    diff = None
    if baseline in _GROUPED_ON_CLIENT:
        pass  # summed from client-side groups below
    elif baseline == "overall":
        reference = historic.mean()

        def diff(img):
            return img.subtract(reference).copyProperties(img, ["system:time_start"])

    else:
        unit, count = ("month", 12) if baseline == "month" else ("day_of_year", 23)

        def window(k):
            if baseline == "month":
                return ee.Filter.calendarRange(
                    ee.Number(k).add(1), ee.Number(k).add(1), "month"
                )
            lo = ee.Number(k).multiply(16).add(1)
            return ee.Filter.calendarRange(lo, lo.add(15), "day_of_year")

        refs = ee.ImageCollection.fromImages(
            ee.List.sequence(0, count - 1).map(
                lambda k: historic.filter(window(k)).mean().set("key", k)
            )
        )

        def diff(img):
            d = img.date()
            key = (
                d.get("month").subtract(1)
                if baseline == "month"
                else d.getRelative("day", "year").divide(16).floor()
            )
            ref = ee.Image(refs.filter(ee.Filter.eq("key", key)).first())
            return img.subtract(ref).copyProperties(img, ["system:time_start"])

    summed = (
        _grouped_cumulative(ee, historic, current, baseline)
        if baseline in _GROUPED_ON_CLIENT
        else current.map(diff).sum()
    )
    cumulative = summed.multiply(factor).clip(ee_geometry)
    return cumulative, ee_geometry, roi_gdf


@register(tags=["io"])
def create_anomaly_tile(
    client: Annotated[
        EarthEngineClient,
        Field(description="A named Google EarthEngine connection.", exclude=True),
    ],
    roi: Annotated[
        AnyGeoDataFrame,
        Field(description="Region of interest to clip the raster to.", exclude=True),
    ],
    baseline_time_range: Annotated[
        BaselineTimeRange,
        Field(
            description="Historic start, analysis start and analysis end.", exclude=True
        ),
    ],
    settings: Annotated[
        AnomalySettings,
        Field(description="Dataset and reference settings.", exclude=True),
    ],
    scale: Annotated[
        int,
        AdvancedField(default=500, description="Resolution in metres for the map."),
    ] = 500,
    palette: Annotated[
        list[str] | SkipJsonSchema[None],
        AdvancedField(
            default=None,
            description="Colour palette, below-reference colour first, as hex strings.",
        ),
    ] = None,
    opacity: Annotated[
        float, Field(description="Opacity of the layer (0.0 to 1.0).", ge=0.0, le=1.0)
    ] = 0.7,
) -> Annotated[BitmapLayerDefinition, Field()]:
    """Per-pixel cumulative anomaly over the analysis period, as a map layer.

    Each image in the analysis period has its reference subtracted at every pixel, and the differences are
    added up. The reference is the mean of the historic period, taken overall, per calendar month, per ISO
    week, per day of year or per MODIS 16-day period. Colours run from red (below the reference) to green (above it) and are centred on
    zero. Large regions can exceed Earth Engine's memory limits; use a coarser scale or a smaller region.
    """
    import base64

    import ee
    import requests

    palette = palette or DEFAULT_PALETTE
    cumulative, ee_geometry, roi_gdf = _cumulative_image(
        ee, roi, baseline_time_range, settings
    )

    stats = cumulative.reduceRegion(
        reducer=ee.Reducer.minMax(), geometry=ee_geometry, bestEffort=True, scale=scale
    ).getInfo()
    values = [v for v in stats.values() if v is not None]
    vmin, vmax = symmetric_limits(
        min(values) if values else None, max(values) if values else None
    )

    bounds = list(roi_gdf.total_bounds)
    # Compute at the dataset's resolution, then smooth for display. Without this, Earth Engine evaluates the
    # whole reference stack at every output pixel of the 1024 px thumbnail (about 40 m for a conservancy),
    # which times out once the reference period spans more than a year or two.
    display = (
        ee.Image(cumulative)
        .reproject(ee.Projection("EPSG:3857").atScale(scale))
        .resample("bilinear")
    )
    thumb_url = display.getThumbURL(
        {
            "region": ee_geometry,
            "dimensions": "1024x1024",
            "format": "png",
            "min": vmin,
            "max": vmax,
            "palette": palette,
        }
    )
    response = requests.get(thumb_url)
    if not response.ok:
        raise RuntimeError(
            f"Earth Engine could not draw the map ({response.status_code}): {response.text[:500]}"
        )
    data_uri = "data:image/png;base64," + base64.b64encode(response.content).decode()

    legend = LegendSegment(
        values=[
            LegendValue(label=label, color=colour)
            for label, colour in legend_labels(vmax, palette)
        ],
        title="Cumulative anomaly",
    )

    return BitmapLayerDefinition(
        image=data_uri, bounds=bounds, opacity=opacity, legend=legend
    )


@register(tags=["io"])
def export_anomaly_geotiff(
    client: Annotated[
        EarthEngineClient,
        Field(description="A named Google EarthEngine connection.", exclude=True),
    ],
    roi: Annotated[
        AnyGeoDataFrame,
        Field(description="Region of interest to clip the raster to.", exclude=True),
    ],
    baseline_time_range: Annotated[
        BaselineTimeRange,
        Field(
            description="Historic start, analysis start and analysis end.", exclude=True
        ),
    ],
    settings: Annotated[
        AnomalySettings,
        Field(description="Dataset and reference settings.", exclude=True),
    ],
    root_path: Annotated[
        str,
        Field(description="Root path for persisting the GeoTIFF.", exclude=True),
    ],
    scale: Annotated[
        int,
        AdvancedField(default=500, description="Resolution in metres of the GeoTIFF."),
    ] = 500,
    filename_prefix: Annotated[
        str | SkipJsonSchema[None],
        AdvancedField(
            default=None, description="Optional filename prefix for the GeoTIFF."
        ),
    ] = None,
) -> Annotated[str, Field(description="Path of the saved GeoTIFF.")]:
    """Save the per-pixel cumulative anomaly of one region as a GeoTIFF, in the units of the dataset."""
    import ee
    import requests

    cumulative, ee_geometry, _ = _cumulative_image(
        ee, roi, baseline_time_range, settings
    )
    download_url = cumulative.getDownloadURL(
        {
            "region": ee_geometry,
            "scale": scale,
            "format": "GEO_TIFF",
            "crs": "EPSG:4326",
        }
    )
    response = requests.get(download_url)
    if not response.ok:
        raise RuntimeError(
            f"Earth Engine could not export the GeoTIFF ({response.status_code}): {response.text[:500]}"
        )
    prefix = filename_prefix or "anomaly"
    return _persist_bytes(
        response.content,
        root_path,
        f"{prefix}_{hashlib.sha256(response.content).hexdigest()[:7]}.tif",
    )
