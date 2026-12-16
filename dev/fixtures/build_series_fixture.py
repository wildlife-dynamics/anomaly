"""Build dev/fixtures/series/series.parquet, the mocked output of get_ee_series.

Two zones with a 16-day series from 2005 to 2024 around a seasonal cycle. From 2020, Zone A runs about
0.01 below its reference and Zone B about 0.01 above it. Run from the repo root:
    python dev/fixtures/build_series_fixture.py
"""

from pathlib import Path

import numpy as np
import pandas as pd

rng = np.random.default_rng(7)
t = pd.date_range("2005-01-01", "2024-12-31", freq="16D", tz="UTC")
frames = []
for name, offset, shift in [("Zone A", 0.0, -0.01), ("Zone B", 0.02, 0.01)]:
    value = 0.15 + 0.03 * np.sin(t.dayofyear.values / 365.25 * 2 * np.pi) + offset
    value = value + rng.normal(0, 0.004, len(t))
    value = np.where(t >= pd.Timestamp("2020-01-01", tz="UTC"), value + shift, value)
    frames.append(pd.DataFrame({"name": name, "time": t, "value": value}))

out = Path(__file__).parent / "series" / "series.parquet"
out.parent.mkdir(parents=True, exist_ok=True)
pd.concat(frames, ignore_index=True).to_parquet(out, index=False)
print(f"wrote {out}")
