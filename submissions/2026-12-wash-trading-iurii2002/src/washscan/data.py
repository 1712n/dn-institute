"""Loading, validation and the §2 definitions (buyer/seller, order, net ratio)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import Config


def load_trades(path: str, cfg: Config) -> tuple[pd.DataFrame, dict]:
    # account ids are read as text, so "001" and "1" stay distinct accounts; no default NA markers,
    # so ids such as "NA" or "NULL" stay accounts (empty fields still count as missing)
    raw = pd.read_csv(path, dtype={cfg.col_taker: str, cfg.col_maker: str},
                      keep_default_na=False, na_values=[""])
    need = [cfg.col_time, cfg.col_price, cfg.col_qty, cfg.col_side, cfg.col_taker, cfg.col_maker]
    missing = [c for c in need if c not in raw.columns]
    if missing:
        raise ValueError(f"missing columns {missing}; set col_* in the config")

    df = pd.DataFrame({
        "trade_id": np.arange(len(raw)),               # row number in the source file
        "time": pd.to_datetime(raw[cfg.col_time], errors="coerce"),   # unparsable -> dropped below
        "price": pd.to_numeric(raw[cfg.col_price], errors="coerce").astype(float),
        "qty": pd.to_numeric(raw[cfg.col_qty], errors="coerce").astype(float),
        "side": raw[cfg.col_side].astype(str).str.upper().str.strip(),
        "taker_id": raw[cfg.col_taker],               # ids are used exactly as written: no trimming,
        "maker_id": raw[cfg.col_maker],               # so "desk" and " desk" stay distinct accounts
    })
    qc = {"rows_in": len(raw), "n_accounts": 0}   # n_accounts filled in once ids are coded

    # invalid rows are dropped before account ids are coded, so a blank id never becomes an account
    blank = lambda s: s.isna() | s.str.strip().eq("")            # empty or whitespace-only id
    no_id = blank(df["taker_id"]) | blank(df["maker_id"])
    bad_num = ~(np.isfinite(df["price"]) & np.isfinite(df["qty"]) & (df["price"] > 0) & (df["qty"] > 0))
    bad = ~df["side"].isin(["BUY", "SELL"]) | bad_num | df["time"].isna() | no_id
    qc["rows_dropped_invalid"] = int(bad.sum())
    qc["rows_bad_time"] = int(df["time"].isna().sum())
    df = df[~bad].copy()

    # account ids -> compact integer codes (works for string ids too)
    ids = pd.concat([df["taker_id"], df["maker_id"]])
    codes, uniq = pd.factorize(ids, sort=True)
    df["taker"] = codes[: len(df)]
    df["maker"] = codes[len(df):]
    df = df.drop(columns=["taker_id", "maker_id"])
    # keep original ids for output: integers only when every id is a canonical int64 ("42", not "042",
    # "-0" or a number too large for int64); otherwise every id stays the original string
    uniq = pd.Index(uniq).astype(str)
    orig = uniq
    if uniq.str.fullmatch(r"0|-?[1-9][0-9]*").all():
        lo, hi = np.iinfo(np.int64).min, np.iinfo(np.int64).max
        if all(lo <= int(x) <= hi for x in uniq):
            orig = uniq.astype(np.int64)
    qc["n_accounts"] = len(uniq)

    dup = df.duplicated(["time", "price", "qty", "side", "taker", "maker"])
    qc["exact_duplicate_rows"] = int(dup.sum())   # kept: partial fills can repeat legitimately

    df = df.sort_values(["time", "trade_id"], kind="stable").reset_index(drop=True)
    df["quote"] = df["price"] * df["qty"]
    buy = df["side"].eq("BUY").to_numpy()
    df["buyer"] = np.where(buy, df["taker"], df["maker"])
    df["seller"] = np.where(buy, df["maker"], df["taker"])
    df["side_i"] = (~buy).astype(np.int8)          # 0 = BUY, 1 = SELL
    df["bin"] = df["time"].dt.floor(f"{cfg.bin_minutes}min")
    # Order = fills sharing (timestamp, taker, side)
    df["order_id"] = df.groupby(["time", "taker", "side_i"], sort=False).ngroup()

    qc.update(
        rows_used=len(df), t_start=str(df["time"].min()), t_end=str(df["time"].max()),
        n_orders=int(df["order_id"].nunique()), base_volume=float(df["qty"].sum()),
        quote_volume=float(df["quote"].sum()),
        self_trades=int((df["taker"] == df["maker"]).sum()),
    )
    # gaps in the tape (possible outages / missing data) longer than 30 minutes
    gap = df["time"].diff().dt.total_seconds()
    big = gap[gap > 1800].sort_values(ascending=False)
    qc["max_gap_minutes"] = float(gap.max() / 60) if len(gap) > 1 else 0.0
    qc["gaps_over_30min"] = "; ".join(f"{df['time'].iat[i - 1]} -> {df['time'].iat[i]} ({g / 60:.0f} min)"
                                      for i, g in big.items())
    return df, {"orig_ids": np.asarray(orig), "qc": qc}


def net_ratio(signed: np.ndarray, qty: np.ndarray) -> float:
    tot = float(np.sum(qty))
    return abs(float(np.sum(signed))) / tot if tot > 0 else np.nan


def account_table(df: pd.DataFrame) -> pd.DataFrame:
    """Per-account volume, trades, maker share, counterparties, net, activity."""
    t = df.groupby("taker").agg(taker_qty=("qty", "sum"), taker_quote=("quote", "sum"),
                                taker_trades=("qty", "size"))
    m = df.groupby("maker").agg(maker_qty=("qty", "sum"), maker_quote=("quote", "sum"),
                                maker_trades=("qty", "size"))
    a = t.join(m, how="outer").fillna(0.0)
    a.index.name = "acc"
    a["qty"] = a.taker_qty + a.maker_qty
    a["quote"] = a.taker_quote + a.maker_quote
    a["trades"] = (a.taker_trades + a.maker_trades).astype(int)
    a["maker_share"] = a.maker_qty / a.qty

    b = df.groupby("buyer").qty.sum()
    s = df.groupby("seller").qty.sum()
    a["bought"] = b.reindex(a.index).fillna(0.0)
    a["sold"] = s.reindex(a.index).fillna(0.0)
    a["net_ratio"] = (a.bought - a.sold).abs() / a.qty

    cp = pd.concat([df[["taker", "maker"]].rename(columns={"taker": "acc", "maker": "cp"}),
                    df[["maker", "taker"]].rename(columns={"maker": "acc", "taker": "cp"})])
    a["n_counterparties"] = cp.drop_duplicates().groupby("acc").size().reindex(a.index).fillna(0).astype(int)

    hours = df["time"].dt.floor("h")
    total_hours = hours.nunique()
    hh = pd.concat([pd.DataFrame({"acc": df.taker, "h": hours}), pd.DataFrame({"acc": df.maker, "h": hours})])
    a["active_hours_share"] = hh.drop_duplicates().groupby("acc").size().reindex(a.index).fillna(0) / total_hours
    return a.sort_values("qty", ascending=False)
