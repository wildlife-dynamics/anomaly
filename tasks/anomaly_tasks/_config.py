from typing import Annotated, Literal

from pydantic import BaseModel, Field
from wt_registry import register

from ._core import BaselineUnit

Collection = Literal[
    "MODIS/061/MCD43A3",
    "MODIS/061/MYD13A1",
    "MODIS/061/MOD11A1",
]

Band = Literal[
    "Albedo_BSA_vis",
    "Albedo_BSA_nir",
    "Albedo_BSA_shortwave",
    "Albedo_WSA_vis",
    "Albedo_WSA_nir",
    "Albedo_WSA_shortwave",
    "NDVI",
    "EVI",
    "LST_Day_1km",
    "LST_Night_1km",
]

# collection -> band -> multiplier that turns the stored integers into real units
# (checked against the Earth Engine catalog: MCD43A3 0.001, MOD11A1 0.02 K; MYD13A1 NDVI/EVI 0.0001)
CATALOGUE: dict[str, dict[str, float]] = {
    "MODIS/061/MCD43A3": {
        "Albedo_BSA_vis": 0.001,
        "Albedo_BSA_nir": 0.001,
        "Albedo_BSA_shortwave": 0.001,
        "Albedo_WSA_vis": 0.001,
        "Albedo_WSA_nir": 0.001,
        "Albedo_WSA_shortwave": 0.001,
    },
    "MODIS/061/MYD13A1": {"NDVI": 0.0001, "EVI": 0.0001},
    "MODIS/061/MOD11A1": {"LST_Day_1km": 0.02, "LST_Night_1km": 0.02},
}


def resolve_dataset(collection: str, band: str) -> tuple[str, str, float]:
    """Collection id, band and scale factor for a collection and band pair from the catalogue."""
    if collection not in CATALOGUE:
        raise ValueError(
            f"Unknown collection {collection!r}. Choose one of {sorted(CATALOGUE)}."
        )
    bands = CATALOGUE[collection]
    if band not in bands:
        raise ValueError(
            f"Band {band!r} is not in {collection}. Bands for this collection: {sorted(bands)}."
        )
    return collection, band, bands[band]


class AnomalySettings(BaseModel):
    """What to take anomalies of, and against which reference. Shared by the series, chart and map."""

    collection: Collection = "MODIS/061/MCD43A3"
    band: Band = "Albedo_BSA_vis"
    mask_water: bool = False
    baseline: BaselineUnit = "month"

    def resolved(self) -> tuple[str, str, float]:
        """Collection id, band and scale factor to use."""
        return resolve_dataset(self.collection, self.band)


@register(
    description="Choose the Earth Engine collection and band, and how the reference value is built."
)
def set_anomaly_settings(
    collection: Annotated[
        Collection,
        Field(
            title="Collection",
            description="Earth Engine image collection. MCD43A3: albedo. MYD13A1: NDVI and EVI. MOD11A1: land surface temperature.",
        ),
    ] = "MODIS/061/MCD43A3",
    band: Annotated[
        Band,
        Field(
            title="Band",
            description="Band to take anomalies of. It must belong to the collection: Albedo_* with MCD43A3, NDVI or EVI with MYD13A1, LST_* with MOD11A1.",
        ),
    ] = "Albedo_BSA_vis",
    mask_water: Annotated[
        bool,
        Field(
            title="Mask Water Bodies",
            description=(
                "Leave lakes and other water out of the calculation and the map. MYD13A1 uses the product's own "
                "land/water flag; other collections use the MODIS MOD44W land/water mask."
            ),
        ),
    ] = False,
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
    """Validate the collection and band pair and return the settings the other anomaly tasks share."""
    settings = AnomalySettings(
        collection=collection, band=band, mask_water=mask_water, baseline=baseline
    )
    settings.resolved()  # fail early on a band that is not in the collection
    return settings
