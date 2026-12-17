from typing import Annotated, Literal, Optional

from pydantic import BaseModel, Field
from pydantic.json_schema import SkipJsonSchema
from wt_registry import register

from ._core import BaselineUnit

Dataset = Literal[
    "Albedo (MODIS MCD43A3, visible black-sky)",
    "NDVI (MODIS MYD13A1 16-day)",
    "Custom",
]

# collection, band, scale factor to real units
_PRESETS: dict[str, tuple[str, str, float]] = {
    "Albedo (MODIS MCD43A3, visible black-sky)": (
        "MODIS/061/MCD43A3",
        "Albedo_BSA_vis",
        0.001,
    ),
    "NDVI (MODIS MYD13A1 16-day)": ("MODIS/061/MYD13A1", "NDVI", 0.0001),
}


def resolve_dataset(
    dataset: str,
    collection: Optional[str],
    band: Optional[str],
    scale_factor: Optional[float],
) -> tuple[str, str, float]:
    """Collection id, band and scale factor for a preset, or for the custom entries."""
    if dataset != "Custom":
        if dataset not in _PRESETS:
            raise ValueError(f"Unknown dataset: {dataset!r}")
        return _PRESETS[dataset]
    if not collection or not band:
        raise ValueError(
            "A custom dataset needs both an image collection id and a band."
        )
    return collection, band, 1.0 if scale_factor is None else float(scale_factor)


class AnomalySettings(BaseModel):
    """What to take anomalies of, and against which reference. Shared by the series, chart and map."""

    dataset: Dataset = "Albedo (MODIS MCD43A3, visible black-sky)"
    collection: Optional[str] = None
    band: Optional[str] = None
    scale_factor: Optional[float] = 1.0
    baseline: BaselineUnit = "month"

    def resolved(self) -> tuple[str, str, float]:
        """Collection id, band and scale factor to use."""
        return resolve_dataset(
            self.dataset, self.collection, self.band, self.scale_factor
        )


@register(
    description="Choose the Earth Engine dataset and how the reference value is built."
)
def set_anomaly_settings(
    dataset: Annotated[
        Dataset,
        Field(
            description="Earth Engine dataset. Choose Custom to enter an image collection and band yourself."
        ),
    ] = "Albedo (MODIS MCD43A3, visible black-sky)",
    collection: Annotated[
        str | SkipJsonSchema[None],
        Field(
            description="Earth Engine image collection id, for example MODIS/061/MCD43A3. Only used for Custom."
        ),
    ] = None,
    band: Annotated[
        str | SkipJsonSchema[None],
        Field(
            description="Band to take anomalies of, for example Albedo_BSA_vis. Only used for Custom."
        ),
    ] = None,
    scale_factor: Annotated[
        float | SkipJsonSchema[None],
        Field(
            description="Multiplier that turns the stored band values into real units "
            "(MODIS bands are stored as scaled integers). Only used for Custom."
        ),
    ] = 1.0,
    baseline: Annotated[
        BaselineUnit,
        Field(
            title="Reference Value",
            description=(
                "'overall' compares with one mean over the whole historic period. 'month', 'week', "
                "'day_of_year' and 'modis_16_day' compare with the historic mean of the same calendar month, "
                "ISO week, day of year or MODIS 16-day period, which removes the seasonal cycle."
            ),
        ),
    ] = "month",
) -> Annotated[AnomalySettings, Field(description="Dataset and reference settings")]:
    """Validate the dataset choice and return the settings the other anomaly tasks share."""
    settings = AnomalySettings(
        dataset=dataset,
        collection=collection,
        band=band,
        scale_factor=scale_factor,
        baseline=baseline,
    )
    settings.resolved()  # fail early on an incomplete Custom entry
    return settings
