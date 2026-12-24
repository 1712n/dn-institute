import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap

BLUE, ORANGE, AQUA, GRAY = "#257de0", "#f47230", "#00b894", "#b8b8b8"
INK, INK2 = "#191919", "#666666"
plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": 0.6, "axes.axisbelow": True,
                     "legend.frameon": False, "figure.dpi": 130, "savefig.bbox": "tight"})
DIVERGING = LinearSegmentedColormap.from_list("div", [ORANGE, "#efefef", BLUE])


def _save(fig, path):
    fig.savefig(path)
    plt.close(fig)


def embedding_map(xy, is_ring, is_pair, path):
    fig, ax = plt.subplots(figsize=(6.2, 5))
    rest = ~is_ring & ~is_pair
    ax.scatter(xy[rest, 0], xy[rest, 1], s=6, c=GRAY, lw=0, label="other accounts")
    ax.scatter(xy[is_pair, 0], xy[is_pair, 1], s=40, c=ORANGE, edgecolor="white", lw=1.5, label="pair 58 / 8240")
    ax.scatter(xy[is_ring, 0], xy[is_ring, 1], s=40, c=BLUE, edgecolor="white", lw=1.5, label="cluster R1 (10 accounts)")
    c = xy[is_ring].mean(0)
    ax.annotate("R1: all 10 members land\non almost the same point", c, xytext=(12, -22), textcoords="offset points", color=INK, fontsize=8)
    ax.set_xticks([]); ax.set_yticks([]); ax.grid(False)
    ax.set_title("Counterparty embedding (t-SNE of the SVD of log-lift), 1,949 accounts", color=INK, loc="left")
    ax.legend(loc="lower right")
    _save(fig, path)


def lift_heatmap(L, labels, n_ring, path):
    fig, ax = plt.subplots(figsize=(7, 6))
    M = np.log10(L).astype(float)
    np.fill_diagonal(M, np.nan)
    im = ax.imshow(M, cmap=DIVERGING, vmin=-1.5, vmax=1.5)
    ax.set_xticks(range(len(labels))); ax.set_xticklabels(labels, rotation=90)
    ax.set_yticks(range(len(labels))); ax.set_yticklabels(labels)
    ax.axhline(n_ring - 0.5, color=INK, lw=1); ax.axvline(n_ring - 0.5, color=INK, lw=1); ax.grid(False)
    cb = fig.colorbar(im, ax=ax, shrink=0.8); cb.set_label("log10(observed / expected volume)")
    ax.set_title("R1 members (top left) vs the 10 largest other accounts", color=INK, loc="left")
    _save(fig, path)


def null_plot(null_internal, obs_internal, null_share, obs_share, path):
    fig, (a, b) = plt.subplots(1, 2, figsize=(10, 3.6))
    a.hist(null_internal, bins=np.logspace(np.log10(null_internal.min() * 0.9), np.log10(obs_internal * 1.1), 60), color=GRAY, edgecolor="white")
    a.axvline(obs_internal, color=BLUE, lw=2)
    a.annotate(f"observed {obs_internal:,.0f}", (obs_internal, a.get_ylim()[1] * 0.9), ha="right", color=INK, xytext=(-6, 0), textcoords="offset points")
    a.set_xscale("log"); a.set_xlabel("volume traded inside R1 (base units, log scale)"); a.set_ylabel("shuffled tapes")
    a.set_title("Random matching null: R1 internal volume", color=INK, loc="left")
    b.hist(null_share, bins=15, color=GRAY, edgecolor="white")
    b.axvline(obs_share, color=BLUE, lw=2)
    b.set_xlim(0, 0.75)
    b.annotate(f"R1 on the real tape: {obs_share:.2f}", (obs_share, b.get_ylim()[1] * 0.9), ha="right", color=INK, xytext=(-6, 0), textcoords="offset points")
    b.set_xlabel("highest median in-group share of any cluster found"); b.set_ylabel("shuffled tapes")
    b.set_title("Full pipeline re-run on shuffled tapes", color=INK, loc="left")
    _save(fig, path)


def fingerprint_map(Z, is_ring, is_look, path):
    fig, ax = plt.subplots(figsize=(6.2, 5))
    rest = ~is_ring & ~is_look
    ax.scatter(Z[rest, 0], Z[rest, 1], s=6, c=GRAY, lw=0, label="other accounts")
    ax.scatter(Z[is_look, 0], Z[is_look, 1], s=40, c=ORANGE, edgecolor="white", lw=1.5, label="behavioural lookalikes (no link to R1)")
    ax.scatter(Z[is_ring, 0], Z[is_ring, 1], s=40, c=BLUE, edgecolor="white", lw=1.5, label="R1 members")
    ax.set_xlabel("PC1"); ax.set_ylabel("PC2")
    ax.set_title("Behavioural profiles, first two principal components", color=INK, loc="left")
    ax.legend(loc="best")
    _save(fig, path)


def flatness_plot(ts, cum, sims, path):
    fig, (a, b) = plt.subplots(1, 2, figsize=(10, 3.6))
    a.plot(ts, cum, color=BLUE, lw=1.4)
    a.axhline(0, color=INK2, lw=0.8)
    a.set_ylabel("combined R1 position vs outside (base)")
    a.set_title("R1 as one book: drifts, then closes at exactly 0.0", color=INK, loc="left")
    a.tick_params(axis="x", rotation=30)
    b.hist(np.log10(sims + 1), bins=40, color=GRAY, edgecolor="white")
    b.axvline(0, color=BLUE, lw=2)
    b.annotate("R1: |net| = 0.0", (0, b.get_ylim()[1] * 0.9), color=INK, xytext=(6, 0), textcoords="offset points")
    b.set_xlabel("log10(|combined weekly net| + 1), random groups of 10")
    b.set_ylabel("simulations")
    b.set_title("Random groups of similar accounts", color=INK, loc="left")
    _save(fig, path)


def digit_plot(tab, path):
    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    colors = [BLUE, ORANGE, GRAY]
    w = 0.27
    for i, (_, r) in enumerate(tab.iterrows()):
        cnt = np.array([r[f"last_digit_{d}"] for d in range(10)], float)
        ax.bar(np.arange(10) + (i - 1) * w, cnt / cnt.sum(), width=w - 0.02, color=colors[i], label=r["set"])
    ax.axhline(0.1, color=INK2, lw=0.8, ls="--")
    ax.set_xticks(range(10)); ax.set_xlabel("last decimal digit of trade size (x.0 ... x.9)")
    ax.set_ylabel("share of trades")
    ax.set_title("People like round lots, the flagged trades do not", color=INK, loc="left")
    ax.legend()
    _save(fig, path)


def pair_plot(P, a, path):
    gap = P["ts"].diff().dt.total_seconds().dropna()
    fig, (x, y) = plt.subplots(1, 2, figsize=(10, 3.6))
    x.hist(gap.clip(upper=900), bins=60, color=ORANGE, edgecolor="white")
    x.set_xlabel("seconds since previous 58/8240 trade (clipped at 900)"); x.set_ylabel("trades")
    x.set_title("A 5-minute timer", color=INK, loc="left")
    k = np.arange(len(P))
    buy_a = (P["buyer"] == a).values
    y.scatter(k[buy_a], P["q"].values[buy_a], s=14, c=BLUE, lw=0, label=f"{a} buys")
    y.scatter(k[~buy_a], P["q"].values[~buy_a], s=34, facecolors="none", edgecolors=ORANGE, lw=1.2, label=f"{a} sells")
    y.set_xlabel("trade number within the pair"); y.set_ylabel("size (base)")
    y.set_title("Every size is traded equally often each way", color=INK, loc="left")
    y.legend(loc="lower left", bbox_to_anchor=(0, 1.08), ncol=2)
    _save(fig, path)


def timeline_plot(hourly, path):
    fig, ax = plt.subplots(figsize=(10, 3.2))
    ax.plot(hourly.index, hourly["R1"] * 100, color=BLUE, lw=1.3, label="R1 internal")
    ax.plot(hourly.index, hourly["P1"] * 100, color=ORANGE, lw=1.3, label="pair 58 / 8240")
    ax.set_ylabel("% of hourly market volume")
    ax.set_title("Flagged volume by hour", color=INK, loc="left")
    ax.legend(loc="lower right", bbox_to_anchor=(1, 1.0), ncol=2)
    _save(fig, path)


def sync_plot(px, blocks, path):
    fig, ax = plt.subplots(figsize=(10, 3.8))
    lo, hi = blocks["t0"].min() - np.timedelta64(6, "h"), blocks["t0"].max() + np.timedelta64(6, "h")
    p = px[(px.index >= lo) & (px.index <= hi)]
    ax.plot(p.index, p.values, color=GRAY, lw=1.0, zorder=1)
    colors = dict(zip(sorted(blocks["group"].unique()), [ORANGE, BLUE]))
    for g, c in colors.items():
        x = blocks[blocks["group"] == g]
        y = px.reindex(x["t0"].dt.floor("5min")).values
        buy = (x["side"] == "BUY").values
        sz = 30 + x["q"].values / 700
        ax.scatter(x["t0"].values[buy], y[buy], s=sz[buy], marker="^", c=c, edgecolors="white", lw=1, zorder=3)
        ax.scatter(x["t0"].values[~buy], y[~buy], s=sz[~buy], marker="v", c=c, edgecolors="white", lw=1, zorder=3)
        ax.scatter([], [], marker="s", c=c, label=f"{g}: " + " ".join(map(str, sorted(x["acc"].unique()))))
    ax.scatter([], [], marker="^", c=INK2, label="buy block"); ax.scatter([], [], marker="v", c=INK2, label="sell block")
    ax.set_ylabel("price (5-min last)")
    ax.set_title("Large taker blocks of the two synchronised groups (marker area ~ size)", color=INK, loc="left")
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.08), ncol=4)
    _save(fig, path)


def second_plot(som, path):
    fig, (x, y) = plt.subplots(2, 1, figsize=(10, 4.6), sharex=True, gridspec_kw={"height_ratios": [3, 2]})
    top = som.nlargest(2, "share")["second"].values
    col = [ORANGE if s in top else BLUE for s in som["second"]]
    x.bar(som["second"], som["share"] * 100, color=col, width=0.8)
    x.axhline(100 / 60, color=INK2, lw=1, ls="--")
    x.text(60.5, 100 / 60, "uniform\n1.67%", ha="left", va="center", color=INK2, fontsize=8)
    x.set_ylabel("% of trades")
    x.set_title("Second of the minute: close to uniform, two small spikes", color=INK, loc="left")
    for s in top:
        r = som[som["second"] == s].iloc[0]
        x.annotate(f":{s:02d}  account {int(r.top_excess_account)}", (s, r.share * 100), xytext=(0, 4), textcoords="offset points", ha="center", fontsize=8, color=INK)
    y.scatter(som["second"], som["taker_buy_share"], s=14, c=col, lw=0)
    y.axhline(0.5, color=INK2, lw=1, ls="--")
    y.set_ylim(0.3, 0.7); y.set_ylabel("taker buy share"); y.set_xlabel("second of the minute")
    _save(fig, path)


def netting_plot(net_in, null, path):
    fig, (a, b) = plt.subplots(1, 2, figsize=(10, 3.6))
    t = net_in.sort_values("net_over_internal_volume")
    a.barh(t["account"].astype(str), t["net_over_internal_volume"] * 100, color=BLUE, height=0.6)
    a.set_xlabel("|net| inside the ring, % of internal volume")
    a.set_title("Each member gives back what it takes", color=INK, loc="left")
    b.hist(null * 100, bins=40, color=GRAY, edgecolor="white")
    obs = net_in["net_over_internal_volume"].max() * 100
    b.axvline(obs, color=BLUE, lw=2)
    b.annotate(f"R1: {obs:.2f}%", (obs, b.get_ylim()[1] * 0.9), color=INK, xytext=(6, 0), textcoords="offset points")
    b.set_xlabel("largest member |net| / internal volume, %")
    b.set_ylabel("simulations")
    b.set_title("Same trades, random direction", color=INK, loc="left")
    _save(fig, path)


def flow_pair_plot(null, obs, lp, label, path):
    fig, (a, b) = plt.subplots(1, 2, figsize=(10, 3.6))
    a.hist(null, bins=25, color=GRAY, edgecolor="white")
    a.axvline(obs, color=BLUE, lw=2)
    a.annotate(f"{label}: {obs:.2f}", (obs, a.get_ylim()[1] * 0.9), xytext=(6, 0), textcoords="offset points", color=INK)
    a.set_xlabel("most negative pair correlation in a shifted tape")
    a.set_ylabel("shifted tapes")
    a.set_title("Opposite minute flows, real vs shifted", color=INK, loc="left")
    col = [BLUE if c < -0.1 else GRAY for c in lp["corr"]]
    b.bar(lp["lag_s"], lp["corr"], color=col, width=0.7)
    b.axhline(0, color=INK2, lw=1)
    b.set_xlabel("lag of the second account, seconds")
    b.set_ylabel("correlation of per-second flow")
    b.set_title(f"{label}: the second account answers 2 to 3 s later", color=INK, loc="left")
    _save(fig, path)
