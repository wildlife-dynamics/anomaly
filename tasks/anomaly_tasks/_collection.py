"""The Earth Engine image collection for an anomaly run, with water optionally masked out."""

from ._config import AnomalySettings

# Products that carry a per-pixel land/water class in their DetailedQA band (bits 11-13, MOD13 layout):
# 0 shallow ocean, 1 land, 2 coastlines and lake shorelines, 3 shallow inland water, 4 ephemeral water,
# 5 deep inland water, 6 moderate or continental ocean, 7 deep ocean. Only class 1 is kept as land.
_QA_LAND_WATER_COLLECTIONS = ("MODIS/061/MYD13A1", "MODIS/061/MOD13A1")
_DETAILED_QA_BAND = "DetailedQA"
_LAND_WATER_BIT_OFFSET = 11
_LAND_WATER_BITS = 0b111
_LAND_CLASS = 1

# Every other collection falls back to the static MODIS MOD44W land/water mask ("water_mask": 1 water, 0 land).
# Same masks as the NDVI trend and map tasks in ecoscope-platform, so the pixels excluded are the same.
_STATIC_WATER_MASK = "MODIS/006/MOD44W"
_WATER_MASK_BAND = "water_mask"


def uses_product_qa(collection_id: str) -> bool:
    """Whether the collection has its own land/water flag, so no separate water layer is needed."""
    return collection_id in _QA_LAND_WATER_COLLECTIONS


def build_collection(ee, settings: AnomalySettings):  # noqa: ANN001, ANN201
    """Image collection of the chosen band, with water pixels masked when settings.mask_water is on."""
    coll_id, band, _ = settings.resolved()
    collection = ee.ImageCollection(coll_id)
    if not settings.mask_water:
        return collection.select(band)

    if uses_product_qa(coll_id):

        def mask(img):  # noqa: ANN001, ANN202
            land = (
                img.select(_DETAILED_QA_BAND)
                .rightShift(_LAND_WATER_BIT_OFFSET)
                .bitwiseAnd(_LAND_WATER_BITS)
                .eq(_LAND_CLASS)
            )
            return (
                img.select(band)
                .updateMask(land)
                .copyProperties(img, ["system:time_start"])
            )

        return collection.select([band, _DETAILED_QA_BAND]).map(mask)

    land = (
        ee.ImageCollection(_STATIC_WATER_MASK)
        .sort("system:time_start", False)
        .first()
        .select(_WATER_MASK_BAND)
        .eq(0)
    )

    def mask_static(img):  # noqa: ANN001, ANN202
        return img.updateMask(land).copyProperties(img, ["system:time_start"])

    return collection.select(band).map(mask_static)
