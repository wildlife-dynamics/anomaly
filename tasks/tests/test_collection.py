from anomaly_tasks._collection import build_collection
from anomaly_tasks._config import AnomalySettings


class _Chain:
    """Records every call so the tests can see how the collection was built."""

    def __init__(self, calls, name):
        self._calls, self._name = calls, name
        calls.append((name, "new"))

    def __getattr__(self, method):
        def call(*args, **kwargs):
            self._calls.append((self._name, method, args))
            if method == "map":
                args[0](_Chain(self._calls, "img"))
            return self

        return call


class _EE:
    def __init__(self):
        self.calls = []

    def ImageCollection(self, cid):  # noqa: N802
        self.calls.append(("collection", cid))
        return _Chain(self.calls, f"coll:{cid}")


def _methods(ee, name_prefix):
    return [c[1] for c in ee.calls if len(c) == 3 and c[0].startswith(name_prefix)]


def test_no_mask_only_selects_band():
    ee = _EE()
    build_collection(ee, AnomalySettings())
    assert ("collection", "MODIS/061/MCD43A3") in ee.calls
    assert ("collection", "MODIS/006/MOD44W") not in ee.calls
    assert _methods(ee, "coll:MODIS/061/MCD43A3") == ["select"]


def test_mask_uses_static_water_layer_for_albedo():
    ee = _EE()
    build_collection(ee, AnomalySettings(mask_water=True))
    assert ("collection", "MODIS/006/MOD44W") in ee.calls
    assert "map" in _methods(ee, "coll:MODIS/061/MCD43A3")
    assert any(c[:2] == ("img", "updateMask") for c in ee.calls if len(c) == 3)


def test_mask_uses_product_qa_for_ndvi():
    ee = _EE()
    build_collection(
        ee,
        AnomalySettings(collection="MODIS/061/MYD13A1", band="NDVI", mask_water=True),
    )
    assert ("collection", "MODIS/006/MOD44W") not in ee.calls
    selects = [c[2][0] for c in ee.calls if len(c) == 3 and c[1] == "select"]
    assert ["NDVI", "DetailedQA"] in selects
    shifts = [c[2] for c in ee.calls if len(c) == 3 and c[1] == "rightShift"]
    assert shifts == [(11,)]
