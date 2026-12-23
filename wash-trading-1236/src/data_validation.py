import hashlib
import numpy as np
import pandas as pd

COLUMNS = "time_exchange price base_amount taker_side user_taker_id user_maker_id".split()


def read(path):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    d = pd.read_csv(path, float_precision="round_trip")
    assert list(d) == COLUMNS and not d.isna().any().any()
    d.columns = ["time", "price", "base", "side", "taker", "maker"]
    d.index = pd.RangeIndex(2, len(d)+2, name="csv_line")
    d["duplicate"] = d.duplicated()
    d.time = pd.to_datetime(d.time, errors="raise")
    assert d.time.is_monotonic_increasing and set(d.side) == {"BUY", "SELL"}
    for col in ["maker", "taker"]:
        assert d[col].dtype.kind == "i" and d[col].min() >= 0
    for col, factor in [("base", 10), ("price", 10000)]:
        scaled = d[col]*factor
        assert (scaled > 0).all() and np.isfinite(scaled).all()
        assert (scaled-scaled.round()).abs().max() < 1e-7
    d["lots"] = (10*d.base).round().astype("int64")
    d["quote_ticks"] = (10000*d.price).round().astype("int64")*d.lots
    buy = d.side.eq("BUY")
    d["buyer"] = d.taker.where(buy, d.maker)
    d["seller"] = d.maker.where(buy, d.taker)
    d["lo"] = np.minimum(d.taker, d.maker)
    d["hi"] = np.maximum(d.taker, d.maker)
    d["signed"] = d.lots.where(d.lo == d.buyer, -d.lots)
    return d, digest
