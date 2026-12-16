from typing import Annotated, cast

import pandas as pd
from ecoscope.platform.annotations import (  # type: ignore[import-untyped]
    AnyDataFrame,
    AnyGeoDataFrame,
)
from ecoscope.platform.connections import (
    EarthEngineClient,  # type: ignore[import-untyped]
)
from ecoscope.platform.tasks.filter._filter import (
    BaselineTimeRange,  # type: ignore[import-untyped]
)
from pydantic import Field
from wt_registry import register

from ._config import AnomalySettings, Dataset, resolve_dataset  # noqa: F401


def series_from_ee_frame(
    ee_df: pd.DataFrame,
    band: str,
    scale_factor: float,
    region_names: dict | None = None,
) -> pd.DataFrame:
    """Turn the table eetools returns (region index, img_date, one column per band) into name, time, value.

    Earth Engine labels each row with the region's position (0, 1, ...). region_names maps that position
    back to the region's own name; positions not in the mapping are kept as they are.
    """
    if band not in ee_df.columns:
        raise ValueError(
            f"Band {band!r} not in Earth Engine result; got columns {list(ee_df.columns)}."
        )
    out = ee_df.reset_index()
    names = out[out.columns[0]]
    if region_names:
        names = names.map(lambda key: region_names.get(key, key))
    out = pd.DataFrame(
        {
            "name": names,
            "time": pd.to_datetime(out["img_date"], utc=True),
            "value": pd.to_numeric(out[band], errors="coerce") * scale_factor,
        }
    )
    return out.sort_values(["name", "time"]).reset_index(drop=True)


@register(tags=["io"])
def get_ee_series(
    client: EarthEngineClient,
    roi: AnyGeoDataFrame,
    baseline_time_range: Annotated[
        BaselineTimeRange,
        Field(
            description="Historic start, analysis start and analysis end. The series covers all of it.",
            exclude=True,
        ),
    ],
    settings: Annotated[
        AnomalySettings,
        Field(description="Dataset and reference settings.", exclude=True),
    ],
    scale: Annotated[
        float,
        Field(
            description="Resolution in metres at which each image is averaged over the region."
        ),
    ] = 500.0,
) -> AnyDataFrame:
    """Mean of one Earth Engine band over each region, for every image from the historic start to the analysis end.

    Returns columns name, time (UTC) and value, with value in real units after the scale factor. Images
    where the region is fully masked give a missing value. The date range follows Earth Engine's filterDate,
    which includes the start and excludes the end.
    """
    import ee
    from ecoscope.io import eetools  # type: ignore[import-untyped]

    coll_id, band_name, factor = settings.resolved()

    img_coll = (
        ee.ImageCollection(coll_id)
        .filterDate(
            baseline_time_range.historical_start.isoformat(),
            baseline_time_range.current_end.isoformat(),
        )
        .select(band_name)
        .sort("system:time_start")
    )

    roi_with_time = roi.reset_index(drop=True)
    region_names = (
        {i: str(n) for i, n in roi_with_time["name"].items()}
        if "name" in roi_with_time.columns
        else None
    )
    roi_with_time["tmp_time"] = baseline_time_range.current_end

    ee_df = eetools.label_gdf_with_temporal_image_collection_by_feature(
        gdf=roi_with_time,
        time_col_name="tmp_time",
        n_before=img_coll.size().getInfo(),
        n_after=0,
        img_coll=img_coll,
        region_reducer=ee.Reducer.mean(),
        scale=scale,
    )
    return cast(
        AnyDataFrame, series_from_ee_frame(ee_df, band_name, factor, region_names)
    )
