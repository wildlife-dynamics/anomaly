import numpy as np
import pandas as pd
import pytest
from anomaly_tasks._core import calculate_cumulative_anomaly

KW = dict(value_col="v", time_col="t", name_col="name")
WINDOWS = dict(
    historical_start="2020-01-01",
    analysis_start="2021-01-01",
    analysis_end="2022-01-01",
)


def _series(values_fn, name="a", start="2020-01-01", end="2022-01-01", freq="16D"):
    t = pd.date_range(start, end, freq=freq, inclusive="left", tz="UTC")
    return pd.DataFrame({"name": name, "t": t, "v": [values_fn(x) for x in t]})


def test_constant_series_has_zero_anomaly():
    out = calculate_cumulative_anomaly(_series(lambda x: 0.5), **KW, **WINDOWS)
    assert np.allclose(out["difference"], 0)
    assert np.allclose(out["cumulative_anomaly"], 0)


def test_step_change_grows_linearly():
    f = lambda x: 0.5 if x < pd.Timestamp("2021-01-01", tz="UTC") else 0.6
    out = calculate_cumulative_anomaly(_series(f), **KW, **WINDOWS)
    assert np.allclose(out["difference"], 0.1)
    assert np.allclose(np.diff(out["cumulative_anomaly"]), 0.1)


def test_half_open_windows():
    df = pd.DataFrame(
        {
            "name": "a",
            "t": pd.to_datetime(
                ["2020-01-01", "2020-06-01", "2021-01-01", "2022-01-01"], utc=True
            ),
            "v": [1.0, 3.0, 5.0, 9.0],
        }
    )
    out = calculate_cumulative_anomaly(df, **KW, **WINDOWS)
    # Image on historical_start is kept in the reference; image on analysis_end is dropped.
    assert out["reference"].iloc[0] == 2.0
    assert len(out) == 1 and out["value"].iloc[0] == 5.0


def test_regions_do_not_mix():
    a = _series(lambda x: 1.0, "a")
    b = _series(lambda x: 1.0 if x < pd.Timestamp("2021-01-01", tz="UTC") else 2.0, "b")
    out = calculate_cumulative_anomaly(pd.concat([a, b]), **KW, **WINDOWS)
    assert np.allclose(out[out.name == "a"]["cumulative_anomaly"], 0)
    assert out[out.name == "b"]["cumulative_anomaly"].iloc[-1] == pytest.approx(
        len(out[out.name == "b"])
    )


def test_missing_value_carries_total_forward():
    df = _series(lambda x: 1.0 if x < pd.Timestamp("2021-01-01", tz="UTC") else 2.0)
    idx = df.index[df.t >= pd.Timestamp("2021-01-01", tz="UTC")][3]
    df.loc[idx, "v"] = np.nan
    out = calculate_cumulative_anomaly(df, **KW, **WINDOWS).reset_index(drop=True)
    assert np.isnan(out.loc[3, "difference"])
    assert out.loc[3, "cumulative_anomaly"] == out.loc[2, "cumulative_anomaly"]


def test_empty_reference_raises():
    df = _series(lambda x: 1.0, start="2021-01-01")
    with pytest.raises(ValueError, match="reference"):
        calculate_cumulative_anomaly(df, **KW, **WINDOWS)


def test_window_order_validated():
    with pytest.raises(ValueError):
        calculate_cumulative_anomaly(
            _series(lambda x: 1.0),
            **KW,
            historical_start="2021-01-01",
            analysis_start="2020-01-01",
            analysis_end="2022-01-01",
        )


def test_monthly_baseline_removes_seasonal_cycle():
    f = lambda x: 0.5 + 0.2 * np.sin(2 * np.pi * x.dayofyear / 365.0)
    df = _series(f, freq="D")
    overall = calculate_cumulative_anomaly(df, **KW, **WINDOWS, baseline="overall")
    monthly = calculate_cumulative_anomaly(df, **KW, **WINDOWS, baseline="month")
    assert (
        overall["cumulative_anomaly"].abs().max()
        > 5 * monthly["cumulative_anomaly"].abs().max()
    )


def test_weighting_makes_daily_and_16_day_comparable():
    step = lambda x: 1.0 if x < pd.Timestamp("2021-01-01", tz="UTC") else 2.0
    daily = calculate_cumulative_anomaly(
        _series(step, freq="D"), **KW, **WINDOWS, weight_by_days=True
    )
    sixteen = calculate_cumulative_anomaly(
        _series(step, freq="16D"), **KW, **WINDOWS, weight_by_days=True
    )
    assert daily["cumulative_anomaly"].iloc[-1] == pytest.approx(365, rel=0.05)
    assert sixteen["cumulative_anomaly"].iloc[-1] == pytest.approx(365, rel=0.05)
    unweighted = calculate_cumulative_anomaly(_series(step, freq="D"), **KW, **WINDOWS)
    assert unweighted["cumulative_anomaly"].iloc[-1] == pytest.approx(365, rel=0.05)
    unweighted16 = calculate_cumulative_anomaly(
        _series(step, freq="16D"), **KW, **WINDOWS
    )
    assert unweighted16["cumulative_anomaly"].iloc[-1] < 30


def test_naive_timestamps_accepted():
    df = _series(lambda x: 1.0)
    df["t"] = df["t"].dt.tz_localize(None)
    out = calculate_cumulative_anomaly(df, **KW, **WINDOWS)
    assert len(out) > 0


def test_aware_windows_with_naive_series():
    df = _series(lambda x: 1.0)
    df["t"] = df["t"].dt.tz_localize(None)
    out = calculate_cumulative_anomaly(
        df,
        **KW,
        historical_start=pd.Timestamp("2020-01-01", tz="UTC"),
        analysis_start=pd.Timestamp("2021-01-01", tz="UTC"),
        analysis_end=pd.Timestamp("2022-01-01", tz="UTC"),
    )
    assert len(out) > 0
