"""Wash trading investigation. Usage: python analysis.py trades.csv outdir"""
import sys, os
from collections import defaultdict, deque
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

src, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
d = pd.read_csv(src, parse_dates=["time_exchange"]).reset_index(drop=True)
d["q"] = d.price * d.base_amount
buy = d.taker_side == "BUY"
d["buyer"] = np.where(buy, d.user_taker_id, d.user_maker_id)
d["seller"] = np.where(buy, d.user_maker_id, d.user_taker_id)
d["t"] = d.time_exchange.astype("int64") // 10**6
total = d.q.sum()

# 1. round trips: A buys from B, then B buys from A within 60s, same size (2%) and price (0.2%).
# Each trade is used at most once: a new trade closes the oldest compatible open trade of the opposite direction.
a = d[["t", "buyer", "seller", "base_amount", "price", "q"]].sort_values("t", kind="stable")
open_legs, matches = defaultdict(deque), []
for t, buyer, seller, size, price, q in a.itertuples(index=False):
    waiting = open_legs.get((seller, buyer))
    found = None
    if waiting:
        while waiting and t - waiting[0][0] > 60_000:
            waiting.popleft()
        for n, (_, size0, price0, q0) in enumerate(waiting):
            if abs(size0 - size) / size0 < 0.02 and abs(price0 - price) / price0 < 0.002:
                found = q0
                del waiting[n]
                break
    if found is None:
        open_legs[(buyer, seller)].append((t, size, price, q))
    else:
        matches.append((min(buyer, seller), max(buyer, seller), found + q))
m = pd.DataFrame(matches, columns=["a", "b", "q"])   # q = notional of both legs
rt = m.groupby(["a", "b"]).agg(roundtrips=("q", "size"), roundtrip_vol=("q", "sum")).reset_index()

# 2. pair table
d["a"] = d[["buyer", "seller"]].min(axis=1); d["b"] = d[["buyer", "seller"]].max(axis=1)
d["a_net"] = np.where(d.buyer == d.a, d.base_amount, -d.base_amount)
d["fixed400"] = (d.q > 399) & (d.q < 401)
p = d.groupby(["a", "b"]).agg(trades=("q", "size"), volume=("q", "sum"), base=("base_amount", "sum"),
                              a_net=("a_net", "sum"), fixed400=("fixed400", "mean")).reset_index()
p["balance"] = 1 - p.a_net.abs() / p.base
p = p.merge(rt, on=["a", "b"], how="left").fillna({"roundtrips": 0, "roundtrip_vol": 0})
# share of each account's volume that goes through this pair
av = pd.concat([d.groupby("buyer").q.sum(), d.groupby("seller").q.sum()], axis=1).fillna(0).sum(axis=1)
p["share_a"] = p.volume / p.a.map(av); p["share_b"] = p.volume / p.b.map(av)
p["max_share"] = p[["share_a", "share_b"]].max(axis=1)

# score: only pairs with real size (>= $100k, >= 20 trades); each component 0..1
s = p[(p.volume >= 1e5) & (p.trades >= 20)].copy()
s["c_balance"] = ((s.balance - 0.8) / 0.2).clip(0, 1)
s["c_roundtrip"] = (s.roundtrip_vol / s.volume * 20).clip(0, 1)
s["c_fixed"] = (s.fixed400 * 2).clip(0, 1)
s["c_conc"] = ((s.max_share - 0.2) / 0.6).clip(0, 1)
s["score"] = (0.35 * s.c_balance + 0.30 * s.c_roundtrip + 0.15 * s.c_fixed + 0.20 * s.c_conc).round(3)
s = s.sort_values("score", ascending=False)
cols = ["a", "b", "trades", "volume", "balance", "roundtrips", "roundtrip_vol", "fixed400", "max_share", "score"]
s[cols].head(50).round(4).to_csv(f"{out}/suspicious_pairs.csv", index=False)

# 3. account table
mk = d.groupby("seller").size().add(d.groupby("buyer").size(), fill_value=0)
taker = d.groupby("user_taker_id").q.sum(); maker = d.groupby("user_maker_id").q.sum()
net = d.assign(sg=np.where(buy, 1, -1) * d.base_amount)
npos = net.groupby("user_taker_id").sg.sum().sub(net.groupby("user_maker_id").sg.sum(), fill_value=0)
gross = d.groupby("user_taker_id").base_amount.sum().add(d.groupby("user_maker_id").base_amount.sum(), fill_value=0)
acc = pd.DataFrame({"trades": mk, "taker_vol": taker, "maker_vol": maker}).fillna(0)
acc["volume"] = acc.taker_vol + acc.maker_vol
acc["maker_share"] = acc.maker_vol / acc.volume
acc["net_to_gross"] = (npos / gross).abs()
acc["volume_share"] = acc.volume / (2 * total)
pairs_top = pd.concat([s.assign(u=s.a), s.assign(u=s.b)]).groupby("u").score.max()
acc["max_pair_score"] = pairs_top
acc = acc.sort_values("volume", ascending=False)
acc.head(50).round(4).reset_index(names="user_id").to_csv(f"{out}/top_accounts.csv", index=False)

# 4. summary numbers
print("trades", len(d), "volume", round(total), "accounts", acc.shape[0])
print("round trips", int(rt.roundtrips.sum()), "vol", round(rt.roundtrip_vol.sum()), "share", round(rt.roundtrip_vol.sum() / total, 4))
print("fixed $400 trades", int(d.fixed400.sum()), "share of volume", round(d[d.fixed400].q.sum() / total, 4))
print("top1/top5/top10 account share of volume:", [round(acc.volume.head(k).sum() / (2 * total), 3) for k in (1, 5, 10)])
print("same-ms taker sweeps: rows sharing (ms, taker)", int(d.duplicated(["t", "user_taker_id"], keep=False).sum()))
print(s[cols].head(15).round(3).to_string())
print(acc.head(10).round(3).to_string())

# 5. block trades: distance from the local price, and large two-way transfers between the same pair
BLOCK = 15_000   # base units
o = d.sort_values("t", kind="stable")
med = o.price.rolling(501, center=True, min_periods=1).median()   # 250 trades on each side
bl = o[o.base_amount > BLOCK].assign(median_price=med)
bl["deviation"] = bl.price / bl.median_price - 1
bl[["time_exchange", "buyer", "seller", "price", "median_price", "deviation", "base_amount"]].round({"median_price": 6, "deviation": 6}).to_csv(f"{out}/block_trades.csv", index=False)
print("block trades", len(bl), "max abs deviation", round(bl.deviation.abs().max(), 4), "under 0.5%", int((bl.deviation.abs() < 0.005).sum()))
# block trades reversed by the same pair within one hour
rev = bl.merge(bl, left_on=["buyer", "seller"], right_on=["seller", "buyer"], suffixes=("_1", "_2"))
rev = rev[(rev.t_2 > rev.t_1) & (rev.t_2 - rev.t_1 <= 3_600_000)]
print(rev[["time_exchange_1", "buyer_1", "seller_1", "base_amount_1", "price_1", "time_exchange_2", "base_amount_2", "price_2"]].to_string(index=False))

# plots
fig, ax = plt.subplots(figsize=(8, 4.5))
ax.scatter(s.balance, s.volume, s=12 + 100 * s.score, c=s.score, cmap="viridis", alpha=.7)
ax.set_xlabel("pair balance (1 = net position change of the pair is zero)"); ax.set_ylabel("pair volume, USD"); ax.set_yscale("log")
ax.set_title("Account pairs: balance vs volume (colour = score)"); fig.tight_layout(); fig.savefig(f"{out}/pairs_balance.png", dpi=130)
fig, ax = plt.subplots(figsize=(8, 4.5))
h = d.groupby(d.time_exchange.dt.floor("h")).q.sum() / 1e6
ax.plot(h.index, h.values); ax.set_ylabel("USD, millions per hour"); ax.set_title("Hourly volume"); fig.autofmt_xdate(); fig.tight_layout(); fig.savefig(f"{out}/hourly_volume.png", dpi=130)
print("baseline: eligible pairs", len(s), "median balance", round(s.balance.median(), 3), "share with balance>0.9", round((s.balance > 0.9).mean(), 3), "n>0.9", int((s.balance > 0.9).sum()))
print("pairs with roundtrip_vol/volume>5%:", int((s.roundtrip_vol / s.volume > 0.05).sum()))
