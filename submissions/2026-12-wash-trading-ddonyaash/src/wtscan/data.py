import numpy as np
import pandas as pd


def load_trades(path):
    """Load the tape, add trade_id (0-based source row), buyer, seller and prevailing price."""
    df = pd.read_csv(path)
    df = df.reset_index(names="trade_id")
    df["ts"] = pd.to_datetime(df["time_exchange"])
    df["q"] = df["base_amount"].astype(float)
    df["usd"] = df["price"] * df["q"]
    side = df["taker_side"].str.upper()
    bad = ~side.isin(["BUY", "SELL"]) | (df["q"] <= 0) | (df["price"] <= 0) | df["ts"].isna()
    df = df[~bad].copy()
    df["taker_side"] = side[~bad]
    is_buy = df["taker_side"] == "BUY"
    df["buyer"] = np.where(is_buy, df["user_taker_id"], df["user_maker_id"])
    df["seller"] = np.where(is_buy, df["user_maker_id"], df["user_taker_id"])
    df = df.sort_values(["ts", "trade_id"]).reset_index(drop=True)
    # prevailing price: last print of the previous distinct timestamp
    last = df.groupby("ts")["price"].last()
    df["prev_px"] = df["ts"].map(last.shift(1))
    df["dev_bps"] = (df["price"] / df["prev_px"] - 1) * 1e4
    return df, int(bad.sum())


def data_quality(df, n_dropped):
    gaps = df["ts"].drop_duplicates().diff().dt.total_seconds() / 60
    rows = {
        "rows_used": len(df),
        "rows_dropped_invalid": n_dropped,
        "exact_duplicate_rows": int(df.duplicated(["time_exchange", "price", "q", "taker_side", "user_taker_id", "user_maker_id"]).sum()),
        "self_trades_taker_eq_maker": int((df["user_taker_id"] == df["user_maker_id"]).sum()),
        "accounts": int(pd.concat([df["user_taker_id"], df["user_maker_id"]]).nunique()),
        "t_start": str(df["ts"].min()),
        "t_end": str(df["ts"].max()),
        "base_volume": round(df["q"].sum(), 1),
        "quote_volume": round(df["usd"].sum(), 1),
        "price_min": df["price"].min(),
        "price_max": df["price"].max(),
        "max_gap_minutes": round(gaps.max(), 1),
        "share_integer_sizes": round((df["q"] == df["q"].round()).mean(), 4),
    }
    return pd.Series(rows, name="value")


def account_volume(df):
    b = df.groupby("buyer")["q"].sum()
    s = df.groupby("seller")["q"].sum()
    n = pd.concat([df["buyer"], df["seller"]]).value_counts()
    out = pd.DataFrame({"trades": n})
    out["bought"] = b.reindex(out.index).fillna(0)
    out["sold"] = s.reindex(out.index).fillna(0)
    out["volume"] = out["bought"] + out["sold"]
    # raw net for analysis; sizes carry one decimal, so a net within 1e-6 of zero is flat (float noise only)
    out["net"] = out["bought"] - out["sold"]
    out["flat"] = out["net"].abs() <= 1e-6
    return out
