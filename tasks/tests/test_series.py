import pandas as pd
import pytest
from anomaly_tasks._series import resolve_dataset, series_from_ee_frame


def test_presets_resolve_with_scale_factors():
    coll, band, factor = resolve_dataset(
        "NDVI (MODIS MYD13A1 16-day)", None, None, None
    )
    assert (coll, band, factor) == ("MODIS/061/MYD13A1", "NDVI", 0.0001)
    assert (
        resolve_dataset("Albedo (MODIS MCD43A3, visible black-sky)", None, None, None)[
            1
        ]
        == "Albedo_BSA_vis"
    )


def test_preset_ignores_custom_fields():
    assert (
        resolve_dataset("NDVI (MODIS MYD13A1 16-day)", "other", "other", 5.0)[0]
        == "MODIS/061/MYD13A1"
    )


def test_custom_needs_collection_and_band():
    with pytest.raises(ValueError, match="collection"):
        resolve_dataset("Custom", None, "B1", 1.0)
    with pytest.raises(ValueError, match="band"):
        resolve_dataset("Custom", "X/Y", "", 1.0)
    assert resolve_dataset("Custom", "X/Y", "B1", 0.5) == ("X/Y", "B1", 0.5)


def test_unknown_dataset_rejected():
    with pytest.raises(ValueError, match="Unknown"):
        resolve_dataset("Mystery", None, None, None)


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
