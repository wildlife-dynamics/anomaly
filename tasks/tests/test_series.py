import pandas as pd
import pytest
from anomaly_tasks._config import resolve_dataset
from anomaly_tasks._series import series_from_ee_frame


def test_catalogue_gives_scale_factors():
    assert resolve_dataset("MODIS/061/MYD13A1", "NDVI") == (
        "MODIS/061/MYD13A1",
        "NDVI",
        0.0001,
    )
    assert resolve_dataset("MODIS/061/MCD43A3", "Albedo_BSA_vis")[2] == 0.001
    assert resolve_dataset("MODIS/061/MOD11A1", "LST_Day_1km")[2] == 0.02


def test_band_must_belong_to_collection():
    with pytest.raises(ValueError, match="not in MODIS/061/MCD43A3"):
        resolve_dataset("MODIS/061/MCD43A3", "NDVI")


def test_unknown_collection_rejected():
    with pytest.raises(ValueError, match="Unknown"):
        resolve_dataset("Mystery", "NDVI")


def _ee_frame():
    df = pd.DataFrame(
        {
            "img_date": [
                "2020-02-01T00:00:00",
                "2020-01-01T00:00:00",
                "2020-01-01T00:00:00",
            ],
            "NDVI": [5000, 4000, None],
        },
        index=pd.Index(["north", "north", "south"], name="name"),
    )
    return df


def test_series_has_name_time_value_sorted_and_scaled():
    out = series_from_ee_frame(_ee_frame(), "NDVI", 0.0001)
    assert list(out.columns) == ["name", "time", "value"]
    assert str(out["time"].dt.tz) == "UTC"
    north = out[out["name"] == "north"]
    assert list(north["value"]) == pytest.approx([0.4, 0.5])
    assert north["time"].is_monotonic_increasing


def test_masked_image_gives_missing_value():
    out = series_from_ee_frame(_ee_frame(), "NDVI", 0.0001)
    assert out[out["name"] == "south"]["value"].isna().all()


def test_missing_band_named_in_error():
    with pytest.raises(ValueError, match="Albedo"):
        series_from_ee_frame(_ee_frame(), "Albedo", 1.0)


def test_unnamed_region_index_still_works():
    df = _ee_frame()
    df.index.name = None
    out = series_from_ee_frame(df, "NDVI", 1.0)
    assert set(out["name"]) == {"north", "south"}


def test_region_position_is_replaced_by_region_name():
    df = pd.DataFrame(
        {
            "img_date": ["2020-01-01T00:00:00", "2020-01-01T00:00:00"],
            "NDVI": [4000, 5000],
        },
        index=pd.Index([0, 1]),
    )
    out = series_from_ee_frame(
        df, "NDVI", 0.0001, {0: "Mara North Conservancy", 1: "Naboisho"}
    )
    assert set(out["name"]) == {"Mara North Conservancy", "Naboisho"}


def test_position_without_a_name_is_kept():
    df = pd.DataFrame(
        {"img_date": ["2020-01-01T00:00:00"], "NDVI": [4000]}, index=pd.Index([3])
    )
    out = series_from_ee_frame(df, "NDVI", 1.0, {0: "x"})
    assert list(out["name"]) == [3]
