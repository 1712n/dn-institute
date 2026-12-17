"""Charts for the report (matplotlib, PNG)."""
from __future__ import annotations

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import networkx as nx  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

COL = {"wash trading": "#c0392b", "monitor": "#e69f00", "not wash": "#7f8c8d", "control": "#2c7fb8"}
plt.rcParams.update({"figure.dpi": 110, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.alpha": 0.25, "font.size": 9})


def _save(fig, gdir, name):
    p = os.path.join(gdir, name)
    fig.tight_layout()
    fig.savefig(p)
    plt.close(fig)
    return os.path.join("figures", name)


def make_all(gdir, df, acc, universe, tested, fun, sus, cands, G, real, ctrl, masks, oid, cfg):
    out = {}

    # 1 funnel
    fig, ax = plt.subplots(figsize=(7, 2.8))
    ax.barh(fun.step[::-1], fun.accounts_left[::-1], color="#34495e")
    for y, v in enumerate(fun.accounts_left[::-1]):
        ax.text(v, y, f" {v:,}", va="center")
    ax.set_xscale("log")
    ax.set_xlabel("accounts left (log)")
    ax.set_title("Stage 1 elimination funnel")
    out["funnel"] = _save(fig, gdir, "01_funnel.png")

    # 2 observed vs expected volume per pair
    fig, ax = plt.subplots(figsize=(6.5, 5))
    t = tested[tested.exp_qty > 0]
    ax.scatter(t.exp_qty, t.qty, s=3, c="#bdc3c7", label="pairs tested")
    o = t[t.over_rep]
    ax.scatter(o.exp_qty, o.qty, s=6, c="#e69f00", label="over-represented")
    lo, hi = max(t.exp_qty.min(), 1e-3), t.qty.max() * 2
    xs = np.logspace(np.log10(lo), np.log10(hi), 10)
    for L, ls in ((1, "-"), (cfg.min_lift, "--"), (cfg.strong_lift, ":")):
        ax.plot(xs, xs * L, ls, c="k", lw=0.8, label=f"lift = {L:g}")
    inside = np.zeros(len(t), bool)
    for r in real[real.verdict == "wash trading"].itertuples():
        inside |= (t.a.isin(r.members) & t.b.isin(r.members)).to_numpy()
    ax.scatter(t.exp_qty[inside], t.qty[inside], s=40, facecolors="none", edgecolors=COL["wash trading"],
               label="pair inside a wash case")
    ax.set_xscale("log"), ax.set_yscale("log")
    ax.set_xlabel("expected volume under random matching (base)")
    ax.set_ylabel("observed volume (base)")
    ax.set_title("Counterparty map: observed vs expected volume per pair")
    ax.legend(fontsize=7, loc="upper left")
    out["pairs"] = _save(fig, gdir, "02_pairs_observed_vs_expected.png")

    # 3 excess share distribution
    from .stage1 import excess_share
    ex = excess_share(tested, acc).excess_share.reindex(universe).fillna(0)
    fig, ax = plt.subplots(figsize=(6.5, 3))
    ax.hist(ex[ex > 0], bins=np.linspace(0, 1, 41), color="#34495e")
    ax.axvline(cfg.min_excess_share, c=COL["wash trading"], ls="--", label=f"cut-off {cfg.min_excess_share:.0%}")
    ax.set_xlabel("excess share (volume to own partners beyond chance / account volume)")
    ax.set_ylabel("accounts")
    ax.set_title(f"Excess share, universe accounts with >0 ({(ex > 0).sum()} of {len(ex)})")
    ax.legend()
    out["excess"] = _save(fig, gdir, "03_excess_share.png")

    # 4 network of strong edges
    if G.number_of_nodes():
        rank = {"wash trading": 0, "monitor": 1, "not wash": 2}
        verdict_of = {}
        for r in real.itertuples():
            for m in r.members:
                if m not in verdict_of or rank[r.verdict] < rank[verdict_of[m]]:
                    verdict_of[m] = r.verdict
        fig, ax = plt.subplots(figsize=(9, 7.5))
        # each connected component in its own grid cell, largest first
        comps = sorted(nx.connected_components(G), key=len, reverse=True)
        ncol = int(np.ceil(np.sqrt(len(comps))))
        pos = {}
        for i, comp in enumerate(comps):
            sub = G.subgraph(comp)
            p_ = nx.spring_layout(sub, seed=cfg.seed) if len(comp) > 2 else {n: np.array([k * 0.6 - 0.3, 0.0])
                                                                            for k, n in enumerate(comp)}
            for n, xy in p_.items():
                pos[n] = np.array([i % ncol, -(i // ncol)]) * 2.6 + np.asarray(xy)
        w = np.array([G[u][v]["weight"] for u, v in G.edges])
        nx.draw_networkx_edges(G, pos, ax=ax, width=0.5 + 3 * w / w.max(), alpha=0.5)
        nodes = list(G.nodes)
        sz = [20 + 300 * np.sqrt(acc.qty.get(n, 0) / acc.qty.max()) for n in nodes]
        nx.draw_networkx_nodes(G, pos, nodelist=nodes, node_size=sz, ax=ax,
                               node_color=[COL.get(verdict_of.get(n, ""), "#bdc3c7") for n in nodes])
        lab = {n: str(oid([n])[0]) for n in nodes if verdict_of.get(n) in ("wash trading", "monitor")}
        nx.draw_networkx_labels(G, pos, labels=lab, font_size=6, ax=ax)
        for k in ("wash trading", "monitor", "not wash"):
            ax.scatter([], [], c=COL[k], label=k)
        ax.scatter([], [], c="#bdc3c7", label="no case")
        ax.legend(fontsize=7)
        ax.set_title(f"Strong edges (lift >= {cfg.strong_lift:g}, >= {cfg.min_pair_trades} trades); node size ~ volume")
        ax.axis("off")
        out["network"] = _save(fig, gdir, "04_network.png")

    # 5 cases vs controls
    fig, ax = plt.subplots(figsize=(6.5, 4.5))
    for v in ("not wash", "monitor", "wash trading"):
        s = real[real.verdict == v]
        ax.scatter(s.inside_share_median, s.lift_perm.clip(upper=1e4), s=18, c=COL[v], label=f"case: {v}")
    cc = ctrl[(ctrl.trades > 0) & np.isfinite(ctrl.lift_perm) & (ctrl.lift_perm > 0)]
    ax.scatter(cc.inside_share_median, cc.lift_perm, s=18, marker="x", c=COL["control"],
               label=f"controls with internal trades ({len(cc)} of {len(ctrl)})")
    ax.set_yscale("log")
    ax.axhline(cfg.strong_lift, c="k", ls=":", lw=0.8)
    ax.set_xlabel("median member share of volume inside the case")
    ax.set_ylabel("lift vs permutation null")
    ax.set_title("Cases vs control groups")
    ax.legend(fontsize=7)
    out["controls"] = _save(fig, gdir, "05_cases_vs_controls.png")

    # 6 per-case panels for top flagged cases
    top = real[real.verdict == "wash trading"].sort_values("quote", ascending=False).head(6)
    if top.empty:
        top = real[real.verdict == "monitor"].sort_values("quote", ascending=False).head(6)
    case_figs = []
    for r in top.itertuples():
        m = masks[r.case_id]
        d = df[m]
        fig, axs = plt.subplots(1, 3, figsize=(12, 3.2))
        h = d.head(60)
        for mem in r.members[:10]:
            pos_ = np.where(h.buyer == mem, h.qty, np.where(h.seller == mem, -h.qty, 0.0)).cumsum()
            axs[0].step(np.arange(len(h)), pos_, where="post", lw=0.9, label=str(oid([mem])[0]))
        axs[0].set_title(f"{r.case_id}: position inside case, first {len(h)} trades")
        axs[0].set_xlabel("case trade #")
        axs[0].legend(fontsize=6, ncol=2)
        vc = d.qty.round(8).value_counts().head(12)
        axs[1].bar([f"{x:g}" for x in vc.index], vc.to_numpy(), color="#34495e")
        axs[1].set_title("most common trade sizes")
        axs[1].tick_params(axis="x", rotation=60, labelsize=6)
        hod = np.bincount(d.time.dt.hour, weights=d.qty, minlength=24)
        mk = np.bincount(df.time.dt.hour, weights=df.qty, minlength=24)
        axs[2].bar(range(24), hod / hod.sum(), color=COL["wash trading"], alpha=0.7, label="case")
        axs[2].plot(range(24), mk / mk.sum(), c="k", lw=1, label="market")
        axs[2].set_title("volume by hour of day (UTC)")
        axs[2].legend(fontsize=6)
        case_figs.append(_save(fig, gdir, f"06_case_{r.case_id}.png"))
    out["cases"] = case_figs

    # 7 market context: price and hourly volume; flagged share per day
    fig, (ax, axb) = plt.subplots(2, 1, figsize=(11, 4.8), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
    h = df.set_index("time").qty.resample("1h").sum()
    flagged = np.zeros(len(df), bool)
    for r in real[real.verdict == "wash trading"].itertuples():
        flagged |= masks[r.case_id]
    ax.bar(h.index, h.to_numpy(), width=1 / 24, color="#bdc3c7", label="market volume / h")
    ax2 = ax.twinx()
    ax2.plot(df.set_index("time").price.resample("1h").last(), c="k", lw=0.8)
    ax2.set_ylabel("price")
    ax.set_ylabel("base volume")
    ax.legend(fontsize=7, loc="upper left")
    ax.set_title("Market volume and price over the period (gaps = hours without trades)")
    dv = df.set_index("time").qty.resample("1D").sum()
    fv = df[flagged].set_index("time").qty.resample("1D").sum().reindex(dv.index).fillna(0)
    axb.bar(dv.index + pd.Timedelta(hours=12), (fv / dv * 100).to_numpy(), width=0.8, color=COL["wash trading"])
    axb.set_ylabel("% of daily volume")
    axb.set_title("Volume flagged as wash trading, share of daily volume")
    out["timeline"] = _save(fig, gdir, "07_timeline.png")
    return out
