#!/usr/bin/env python3
"""Wash-trading screening. Usage: python analyze.py path/to/trades.csv [--out results]"""
import argparse, itertools, os
import numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.dates as mdates

ap = argparse.ArgumentParser(); ap.add_argument("csv"); ap.add_argument("--out", default="results")
args = ap.parse_args(); os.makedirs(args.out, exist_ok=True)
out = lambda f: os.path.join(args.out, f)
SEED, WINDOW, TOL, PERMS = 42, 600_000, 0.01, 2000
rng = np.random.default_rng(SEED)

d = pd.read_csv(args.csv)
d["t"] = pd.to_datetime(d.time_exchange); d["ms"] = d.t.values.astype("datetime64[ms]").astype(np.int64)
d["q"] = d.price * d.base_amount
tk, mk = d.user_taker_id.values, d.user_maker_id.values
buy = (d.taker_side == "BUY").values
d["buyer"], d["seller"] = np.where(buy, tk, mk), np.where(buy, mk, tk)
d["a"], d["b"] = np.minimum(tk, mk), np.maximum(tk, mk)
d["signed"] = np.where(d.buyer == d.a, 1, -1) * d.base_amount
N = 100_000
key = (d.a * N + d.b).values

def match(t, sg):
    """One-to-one FIFO match of opposite trades: size within TOL, at most WINDOW ms apart."""
    opened, res = {1: [], -1: []}, []
    for i in range(len(t)):
        s = 1 if sg[i] > 0 else -1; size = abs(sg[i]); other = opened[-s]
        while other and t[i] - t[other[0]] > WINDOW: other.pop(0)
        for k, j in enumerate(other):
            if abs(size - abs(sg[j])) <= TOL * max(size, abs(sg[j])):
                res.append((j, i)); other.pop(k); break
        else: opened[s].append(i)
    return res

def round_trip(x, sg_col):
    """Observed round-trip share vs. (size, side) shuffled among the same timestamps within a day."""
    t, sg, q = x.ms.values, x[sg_col].values, x.q.values
    days = t // 86_400_000
    blocks = [np.where(days == v)[0] for v in np.unique(days)]
    share = lambda m, w: sum(w[i] + w[j] for i, j in m) / w.sum()
    m = match(t, sg); obs = share(m, q); null = np.zeros(PERMS); perm = np.arange(len(t))
    hits = 0
    for r in range(PERMS):
        for ix in blocks: perm[ix] = rng.permutation(ix)
        null[r] = share(match(t, sg[perm]), q[perm])
    lag = np.median([(t[j] - t[i]) / 1000 for i, j in m]) if m else np.nan
    return dict(rt_share=obs, null_share=null.mean(), p_value=(1 + (null >= obs - 1e-12).sum()) / (PERMS + 1),
                matches=len(m), median_lag_s=lag)

def bh(p, m):
    """Benjamini-Hochberg q-values, m = number of eligible hypotheses (untested ones count as p=1)."""
    p = np.asarray(p); o = np.argsort(p); v = p[o] * m / np.arange(1, len(p) + 1)
    res = np.empty_like(p); res[o] = np.minimum(np.minimum.accumulate(v[::-1])[::-1], 1); return res

# ---------- pairs: excess volume vs. shuffled counterparties ----------
g = d.groupby(key)
P = pd.DataFrame(dict(trades=g.size(), quote=g.q.sum(), base=g.base_amount.sum(), net=g.signed.sum()))
P["balance"] = 1 - P.net.abs() / P.base
P = P[(P.trades >= 30) & (P.quote >= 50_000)].copy()
index = pd.Index(P.index)
strata = list(d.groupby([d.t.dt.floor("h"), d.taker_side]).indices.values())
sim = np.zeros((200, len(P)))
for r in range(len(sim)):
    m = mk.copy()
    for ix in strata: m[ix] = mk[rng.permutation(ix)]
    j = index.get_indexer(np.minimum(tk, m) * N + np.maximum(tk, m)); ok = j >= 0
    sim[r] = np.bincount(j[ok], weights=d.q.values[ok], minlength=len(P))
P["expected_quote"] = sim.mean(0); P["excess_ratio"] = P.quote / (P.expected_quote + 1000)
P.insert(0, "account_a", P.index // N); P.insert(1, "account_b", P.index % N)

# timing test on pairs with enough volume
elig = P[P.quote > 100_000]
rows = {}
for k, x in d[np.isin(key, elig.index)].groupby(key[np.isin(key, elig.index)]):
    mm = match(x.ms.values, x.signed.values)
    if sum(x.q.values[i] + x.q.values[j] for i, j in mm) / x.q.sum() >= 0.3:
        rows[k] = round_trip(x, "signed")
R = pd.DataFrame.from_dict(rows, orient="index"); R["q_value"] = bh(R.p_value, len(elig))
P = P.join(R); P.sort_values("quote", ascending=False).to_csv(out("pair_metrics.csv"), index=False)

# ---------- taker orders: same account flipping side ----------
O = d.groupby(["user_taker_id", "ms", "taker_side"]).agg(base=("base_amount", "sum"), q=("q", "sum"), fills=("q", "size")).reset_index()
O["signed"] = np.where(O.taker_side == "BUY", O.base, -O.base)
rows, m_elig = [], 0
for u, x in O.groupby("user_taker_id"):
    if len(x) < 20 or x.q.sum() < 1e5: continue
    m_elig += 1
    mm = match(x.ms.values, x.signed.values)
    if sum(x.q.values[i] + x.q.values[j] for i, j in mm) / x.q.sum() >= 0.3:
        rows.append(dict(account=u, orders=len(x), quote=x.q.sum(), **round_trip(x, "signed")))
T = pd.DataFrame(rows); T["q_value"] = bh(T.p_value, m_elig)
T["excess"] = T.rt_share - T.null_share
T.sort_values("excess", ascending=False).to_csv(out("taker_cycles.csv"), index=False)

# ---------- identical unusual order sizes across accounts ----------
B = O[(O.base >= 1000) & (O.fills >= 5)].copy()
B["size10"] = (B.base * 10).round().astype(int); B = B[B.size10 % 100 != 0]
rows = []
for s, x in B.groupby("size10"):
    for r, v in itertools.combinations(x.sort_values("ms").itertuples(), 2):
        if r.user_taker_id != v.user_taker_id and abs(v.ms - r.ms) <= 3_600_000:
            rows.append((s / 10, *sorted([r.user_taker_id, v.user_taker_id]), abs(v.ms - r.ms) / 1000))
S = pd.DataFrame(rows, columns=["base_size", "account_a", "account_b", "seconds_apart"])
S.to_csv(out("shared_order_sizes.csv"), index=False)

ep = d[d.user_taker_id.isin([2224, 8515])]
ep[["time_exchange", "price", "base_amount", "taker_side", "user_taker_id", "user_maker_id"]].to_csv(out("episode_2224_8515.csv"), index=False)

# ---------- duplicate sensitivity & summary ----------
cols = ["time_exchange", "price", "base_amount", "taker_side", "user_taker_id", "user_maker_id"]
dup = d.duplicated(cols)
x = d[~dup]
flag = P[(P.excess_ratio > 5) & (P.balance > 0.8)]
kx = (x.a * N + x.b).values
summary = dict(rows=len(d), accounts=len(set(tk) | set(mk)), quote_turnover=d.q.sum(), self_trades=int((tk == mk).sum()),
    identical_rows=int(dup.sum()), eligible_pairs=len(P), flagged_pairs=len(flag), flagged_quote_share=flag.quote.sum() / d.q.sum(),
    flagged_quote_share_dedup=x[np.isin(kx, flag.index)].q.sum() / x.q.sum(),
    timing_pairs_eligible=len(elig), taker_accounts_eligible=m_elig)
pd.Series(summary).to_csv(out("summary.csv"), header=False)

# ---------- figures ----------
BLUE, ORANGE, AQUA, INK, GRID = "#2a78d6", "#eb6834", "#1baf7a", "#52514e", "#e5e4e0"
plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": GRID, "text.color": "#0b0b0b",
    "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK, "grid.color": GRID, "font.size": 10, "savefig.dpi": 150})
def save(f, name): f.tight_layout(); f.savefig(out(name)); plt.close(f)

v = d.groupby(d.t.dt.strftime("%d %b")).q.sum() / 1e6
f, ax = plt.subplots(figsize=(8, 3.5)); ax.bar(v.index, v.values, color=BLUE, width=0.6)
ax.set_title("Daily turnover, quote currency (millions)"); ax.grid(axis="y"); ax.set_axisbelow(True); save(f, "fig1_daily_turnover.png")

lo, hi = pd.Timestamp("2026-09-22 20:00"), pd.Timestamp("2026-09-22 21:10")
w = d[(d.t >= lo) & (d.t <= hi)]; price = w.set_index("t").price.resample("10s").median().dropna()
f, (a1, a2) = plt.subplots(2, 1, figsize=(9, 6), sharex=True, height_ratios=[1, 1.4])
a1.plot(price.index, price.values, color=INK, lw=1.5); a1.set_title("Market price, 10 s median"); a1.grid()
e = O[O.user_taker_id.isin([2224, 8515])].copy(); e["t"] = pd.to_datetime(e.ms, unit="ms"); e = e[(e.t >= lo) & (e.t <= hi)]
for u, c, mark in [(2224, BLUE, "o"), (8515, ORANGE, "D")]:
    z = e[e.user_taker_id == u]; a2.scatter(z.t, z.signed, color=c, marker=mark, s=60, label=f"account {u}", edgecolor="white", lw=1.5)
a2.axhline(0, color=INK, lw=0.8); a2.grid(); a2.legend(frameon=False, ncol=2)
a2.set_title("Taker orders (above zero = buy, below = sell), base units"); a2.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
save(f, "fig2_episode_2224_8515.png")

f, ax = plt.subplots(figsize=(8, 5)); hit = (P.excess_ratio > 5) & (P.balance > 0.8)
for mask, c, lab in [(~hit, "#b5b4ae", "other pairs"), (hit, BLUE, "excess > 5x and balance > 0.8")]:
    ax.scatter(P[mask].balance, P[mask].excess_ratio.clip(lower=0.05), s=18, color=c, label=lab, edgecolor="white", lw=0.5)
ax.set_yscale("log"); ax.set_xlabel("two-way balance (1 = net position zero)"); ax.set_ylabel("observed / expected volume")
ax.set_title("Account pairs vs. shuffled-counterparty baseline"); ax.legend(frameon=False); ax.grid(); save(f, "fig3_pairs.png")

z = T.sort_values("excess", ascending=False).head(12).iloc[::-1]; y = np.arange(len(z))
f, ax = plt.subplots(figsize=(8, 5)); ax.hlines(y, z.null_share, z.rt_share, color=GRID, lw=2)
ax.scatter(z.null_share, y, color=ORANGE, marker="D", s=50, label="shuffled baseline"); ax.scatter(z.rt_share, y, color=BLUE, s=60, label="observed")
ax.set_yticks(y, z.account.astype(str)); ax.set_xlim(0, 1); ax.set_title("Share of taker volume reversed within 10 min"); ax.legend(frameon=False); ax.grid(axis="x")
save(f, "fig4_taker_cycles.png")

print(pd.Series(summary).to_string())
print(T.sort_values("excess", ascending=False).round(4).head(15).to_string(index=False))
print(R.join(P[["account_a", "account_b", "quote", "excess_ratio", "balance"]], rsuffix="_").sort_values("q_value").head(15).round(4).to_string(index=False))
print(len(S)); print(S.groupby(["account_a", "account_b"]).agg(n=("base_size", "size"), sizes=("base_size", "nunique"), med=("seconds_apart", "median")).sort_values(["sizes", "n"], ascending=False).head(10))

# ---------- prioritised findings ----------
def profile(u):
    f = d[(d.user_taker_id == u) | (d.user_maker_id == u)]
    cp = np.where(f.user_taker_id == u, f.user_maker_id, f.user_taker_id)
    share = f.q.groupby(cp).sum() / f.q.sum()
    b, s = f[f.buyer == u], f[f.seller == u]
    return dict(quote=round(f.q.sum()), taker_fill_share=(f.user_taker_id == u).mean(),
        net_to_gross=abs(b.base_amount.sum() - s.base_amount.sum()) / f.base_amount.sum(),
        top_counterparty=int(share.idxmax()), top_counterparty_share=share.max(),
        avg_buy=b.q.sum() / b.base_amount.sum(), avg_sell=s.q.sum() / s.base_amount.sum())
F = []
for u in (2224, 8515):
    F.append(dict(priority=1, account=u, pattern="order sizes identical to the other account of 2224/8515, repeated side flips", **profile(u),
        alternative="one strategy or owner splitting legitimate execution; copy trading; UI size preset", confidence="medium"))
for r in T[(T.q_value < 0.05) & ~T.account.isin([2224, 8515])].sort_values("excess", ascending=False).itertuples():
    F.append(dict(priority=2, account=r.account, pattern=f"{r.rt_share:.0%} of taker volume reversed within 10 min (baseline {r.null_share:.0%}), median lag {r.median_lag_s:.0f}s",
        **profile(r.account), alternative="scalping, stop-loss/take-profit, arbitrage with another venue", confidence="low"))
F = pd.DataFrame(F); F.round(4).to_csv(out("findings.csv"), index=False)
print(F.drop(columns=["pattern", "alternative"]).round(3).to_string(index=False))

# ---------- benign automation: orders locked to a 30 s clock ----------
rows = []
for u, x in O.groupby("user_taker_id"):
    if len(x) < 100: continue
    R30 = abs(np.exp(2j * np.pi * (x.ms.values % 30_000) / 30_000).mean())
    if R30 > 0.9:
        rows.append(dict(account=u, orders=len(x), phase_concentration=R30, quote=x.q.sum(),
                         dominant_side_share=x.taker_side.value_counts(normalize=True).max()))
pd.DataFrame(rows).to_csv(out("clockwork_accounts.csv"), index=False)
print("clockwork accounts", len(rows), min(r["dominant_side_share"] for r in rows))
