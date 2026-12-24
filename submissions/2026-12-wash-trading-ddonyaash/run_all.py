"""Run the whole investigation: python run_all.py --data data/xms-challenge-data.csv"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.manifold import TSNE

sys.path.insert(0, str(Path(__file__).parent / "src"))
from wtscan import clips, data, flows, literature, embedding, evidence, figures, fingerprints, matrices, pairs, sync  # noqa: E402

CFG = {
    "seed": 7,
    "cell_minutes": 5,              # random matching null: same 5-minute bin and taker side
    "min_trades": 30,               # accounts with fewer trades are not embedded (their trades still count)
    "svd_k": 32,
    "hdbscan_min_cluster_size": 3,
    "max_cluster_size": 200,        # larger clusters are the general market, not a group
    "min_internal_share": 0.25,     # median member trades >= 25% of its volume inside the group
    "min_internal_lift": 5.0,       # group trades with itself >= 5x what random matching gives
    "grid_svd_k": [16, 32, 64],
    "grid_min_cluster_size": [2, 3, 5],
    "grid_seeds": [0, 1, 2],
    "n_null_runs": 200,
    "n_null_full_pipeline": 30,
    "n_flat_sims": 20000,
    "pair_min_trades": 10,
    "pair_min_lift": 5.0,
    "pair_min_share": 0.05,
    "fp_pca_var": 0.9,
    "fp_min_cluster_size": 8,
    "fp_min_samples": 3,
    # other suspicious activity: synchronised one-sided taker orders
    "sync_block_gap_s": 60,         # taker fills of one account and side with pauses <= 60 s form one order block
    "sync_min_block": 20000,        # only blocks of >= 20,000 base
    "sync_window_s": 600,           # two accounts' blocks count as simultaneous if they start within 10 minutes
    "sync_occasion_sep_s": 3600,    # coincidences less than 1 hour apart are one occasion
    "sync_min_occasions": 2,
    "sync_hub_partners": 10,        # accounts coinciding with >= 10 others are busy-minute liquidity, not used to form groups
    "sync_grid_blocks": [15000, 20000, 30000],
    "sync_grid_hubs": [5, 8, 10, 15],
    "n_sync_null": 200,
    # opposite position flows: pairs that never trade with each other but keep taking opposite sides
    "flow_min_trades": 100,         # accounts with >= 100 trades
    "flow_clip": 3,                 # flow in units of the account's median active-minute flow, clipped at +-3
    "flow_trend_minutes": 61,       # centred rolling mean removed, so hours-long one-way bots do not pair up
    "flow_min_shared": 50,          # pairs active together in >= 50 minutes
    "n_flow_null": 100,
    "flow_alpha": 0.05,             # flag a pair if fewer than 5% of shifted tapes have any pair this negative
    "flow_max_lag_s": 10,
    # mechanics of a flagged pair
    "mirror_min_order": 100,        # taker orders of >= 100 base
    "mirror_window_s": 5,
    "mirror_tol": 0.01,
    # standard market-health checks
    "clip_top_sizes": 15,
    "clip_min_trades": 200,         # accounts with >= 200 trades are checked for a dominant size
    "clip_min_share": 0.5,          # dominant size carries >= 50% of the account's trades
    "clip_one_sided": 0.1,          # buy share <= 10% or >= 90% on the clip reads as one-sided
    "hill_k": 500,                  # largest trades per day used for the tail exponent
    # published detectors used as cross checks
    "vw_min_count": 100,            # Victor and Weintraud: candidate sets appear as an SCC at least 100 times
    "vw_windows": ["1h", "1D", "7D"],
    "vw_margin": 0.01,              # every account within 1% of the mean trade size
    "nw_c": 0.005,                  # Sirolly et al.: position closed when |pos| <= 0.5% of its running max
    "nw_rho": 0.5,
    "nw_tol": 1e-5,
    "nw_thetas": [0.8, 0.85, 0.9, 0.95],
    "n_netting_sims": 2000,
}


def _stop(fd, N, msg):
    """Write what exists so far and stop: the case sections below need the cases they describe."""
    N["stopped_early"] = msg
    with open(fd / "numbers.json", "w") as f:
        json.dump(N, f, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    with open(fd / "config_used.json", "w") as f:
        json.dump(CFG, f, indent=1)
    print("stopped:", msg)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/xms-challenge-data.csv")
    ap.add_argument("--out", default=".")
    args = ap.parse_args()
    out = Path(args.out)
    fd, figd = out / "findings", out / "report" / "figures"
    fd.mkdir(parents=True, exist_ok=True)
    figd.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(CFG["seed"])
    N = {}

    # 0. load
    df, dropped = data.load_trades(args.data)
    dq = data.data_quality(df, dropped)
    dq.to_csv(fd / "00_data_quality.csv")
    acc = data.account_volume(df)
    print("rows", len(df), "accounts", len(acc))

    # 1. view 1: counterparty embedding
    df = matrices.add_cells(df, CFG["cell_minutes"])
    U, ix = matrices.universe(df, CFG["min_trades"])
    pm = matrices.PairMatrices(df, U, ix)
    both_in = df["user_taker_id"].isin(U) & df["user_maker_id"].isin(U)
    N["universe_accounts"] = len(U)
    N["universe_volume_coverage"] = round(df.loc[both_in, "q"].sum() / df["q"].sum(), 4)
    Z, lab, cl = embedding.run_view(pm.O_q, pm.E_q, U, CFG, seed=CFG["seed"], outside=pm.outside)
    cl.sort_values("internal_lift", ascending=False).to_csv(fd / "01_counterparty_clusters.csv", index=False)
    flagged = embedding.flag(cl, CFG).sort_values("internal_volume", ascending=False)
    groups = {f"R{i + 1}": [int(x) for x in m.split()] for i, m in enumerate(flagged["members"])}
    N["view1_clusters"] = int(len(cl))
    N["view1_flagged_groups"] = {k: v for k, v in groups.items()}
    print("view 1 flagged:", groups)
    if "R1" not in groups:
        return _stop(fd, N, "view 1 flagged no group; the screen outputs are written, the case sections are skipped")
    ring = groups["R1"]
    ring_idx = ix[ring].values

    # stability and null
    grid = embedding.stability_grid(pm.O_q, pm.E_q, U, CFG, ring, pm.outside)
    grid.to_csv(fd / "03_stability_grid.csv", index=False)
    N["grid_runs"] = len(grid)
    N["grid_runs_exact_ring"] = int((grid["best_jaccard_with_ring"] == 1).sum())
    N["grid_runs_ring_jaccard_ge_0.7"] = int((grid["best_jaccard_with_ring"] >= 0.7).sum())
    N["grid_runs_extra_groups"] = int((grid["flagged_clusters"] > 1).sum())
    nulls, null_int = embedding.null_runs(df, pm, CFG, ring_idx)
    nulls.to_csv(fd / "04_null_full_pipeline.csv", index=False)
    pd.Series(null_int, name="R1_internal_volume_shuffled").to_csv(fd / "04b_null_R1_internal_volume.csv", index=False)
    r1 = embedding.group_stats(ring_idx, pm.O_q, pm.E_q, pm.outside)
    N["R1_stats"] = {k: round(float(v), 4) for k, v in r1.items()}
    N["null_R1_internal_max"] = round(float(null_int.max()), 1)
    N["null_R1_internal_mean"] = round(float(null_int.mean()), 1)
    N["null_R1_p"] = (1 + int((null_int >= r1["internal_volume"]).sum())) / (1 + len(null_int))
    N["null_full_runs_with_flag"] = int((nulls["flagged_clusters"] > 0).sum())
    N["null_full_max_median_internal_share"] = round(float(nulls["max_median_internal_share"].max()), 3)
    print("null:", N["null_R1_p"], N["null_full_runs_with_flag"], N["null_full_max_median_internal_share"])

    # 2. pairs
    ps = pairs.pair_screen(df, pm, acc["volume"], CFG)
    ps["inside_group"] = ps.apply(lambda r: any(r["a"] in g and r["b"] in g for g in groups.values()), axis=1)
    ps[ps["flag"] | (ps["lift_trades"] >= 3)].to_csv(fd / "07_pair_screen.csv", index=False)
    pf = ps[ps["flag"] & ~ps["inside_group"]]
    pair_cases = {f"P{i + 1}": [int(r.a), int(r.b)] for i, r in enumerate(pf.itertuples())}
    N["pairs_tested"] = len(ps)
    N["pairs_bonferroni_family"] = len(pm.U) * (len(pm.U) - 1) // 2
    N["pairs_flagged"] = int(ps["flag"].sum())
    N["pairs_flagged_inside_R1"] = int((ps["flag"] & ps["inside_group"]).sum())
    N["pairs_flagged_outside"] = {k: v for k, v in pair_cases.items()}
    mech, Pt = [], {}
    for k, (a, b) in pair_cases.items():
        m, P = pairs.pair_mechanics(df, a, b)
        m["case"] = k
        mech.append(m)
        Pt[k] = P
    pd.DataFrame(mech).to_csv(fd / "08_pair_mechanics.csv", index=False)
    N["pair_mechanics"] = mech
    print("pairs:", pair_cases)
    if "P1" not in pair_cases:
        return _stop(fd, N, "the pair screen flagged no pair outside R1; the case sections that compare R1 and P1 are skipped")

    # 3. view 2: behavioural profiles
    prof = fingerprints.profiles(df, U)
    Zf, labf, pca = fingerprints.cluster_profiles(prof, CFG)
    prof["fingerprint_cluster"] = labf
    prof["counterparty_cluster"] = pd.Series(lab, index=U).reindex(prof.index).values
    prof.round(4).to_csv(fd / "05_account_profiles.csv")
    ring_fp = prof.loc[ring, "fingerprint_cluster"]
    N["fp_pcs"] = int(Zf.shape[1])
    N["fp_clusters"] = int(labf.max() + 1)
    N["fp_ring_labels"] = sorted(set(ring_fp.tolist()))
    same = prof[prof["fingerprint_cluster"] == ring_fp.mode().iloc[0]].index
    look = [int(a) for a in same if a not in ring]
    near = fingerprints.nearest_to_group(Zf, prof.index, ring, 15)
    lk = []
    for a in look:
        i = ix[a]
        lk.append({"account": a, "trades": int(acc.loc[a, "trades"]), "volume": round(acc.loc[a, "volume"], 1),
                   "trades_with_R1": int(pm.O_n[i, ring_idx].sum()), "expected_trades_with_R1": round(pm.E_n[i, ring_idx].sum(), 1),
                   "volume_with_R1": round(pm.O_q[i, ring_idx].sum(), 1),
                   "top_partner_share": round(prof.loc[a, "top_cp_share"], 3),
                   "counterparties": int(np.exp(prof.loc[a, "log_counterparties"]).round()),
                   "net_ratio": round(prof.loc[a, "net_ratio"], 3),
                   "flagged_pairs": int(ps[ps["flag"] & ((ps["a"] == a) | (ps["b"] == a))].shape[0])})
    lk = pd.DataFrame(lk)
    lk.to_csv(fd / "06_lookalikes.csv", index=False)
    near.to_csv(fd / "06b_nearest_profiles_to_R1.csv", index=False)
    N["lookalikes"] = lk.to_dict("records")
    print("fingerprint ring labels", N["fp_ring_labels"], "lookalikes", look)

    # 4. evidence on the flagged cases
    cases = {**{k: v for k, v in groups.items()}, **pair_cases}
    inner_r1, ext_r1, rest = evidence.split_trades(df, ring)
    mt = evidence.member_table(df, ring, acc)
    mt.to_csv(fd / "09_R1_members.csv", index=False)
    flat, sims = evidence.group_flatness_test(acc, ring, CFG, rng)
    N["R1_flatness"] = flat
    pair_tr = pd.concat(Pt.values()) if Pt else df.iloc[:0]
    rest_all = df[~df["trade_id"].isin(inner_r1["trade_id"]) & ~df["trade_id"].isin(pair_tr["trade_id"])]
    parts = {"R1 internal": inner_r1, "pair 58 / 8240": pair_tr, "rest of market": rest_all}
    dig = evidence.size_digit_table(parts)
    dig.to_csv(fd / "10_size_digits.csv", index=False)
    beh = evidence.behaviour_table({"R1 internal": inner_r1, "R1 vs outside": ext_r1, "pair 58 / 8240": pair_tr, "rest of market": rest_all})
    beh.to_csv(fd / "11_trade_behaviour.csv", index=False)
    N["digits"] = dig.drop(columns=[c for c in dig.columns if c.startswith("last_digit_")]).to_dict("records")
    N["behaviour"] = beh.to_dict("records")
    N["R1_members"] = mt.to_dict("records")
    N["R1_internal_trades"] = len(inner_r1)
    N["R1_internal_volume"] = round(inner_r1["q"].sum(), 1)
    N["R1_internal_usd"] = round(inner_r1["usd"].sum(), 0)
    N["R1_daily_internal_volume"] = {str(k): round(v, 1) for k, v in inner_r1.groupby(inner_r1["ts"].dt.date)["q"].sum().items()}
    # turnover benchmark: whole-week volume / max |position| for active accounts
    act = acc[acc["trades"] >= 300].index
    to = []
    for a in act:
        T = df[(df["buyer"] == a) | (df["seller"] == a)]
        pos = np.cumsum(np.where(T["buyer"] == a, 1, -1) * T["q"].values)
        to.append({"account": a, "turnover_whole_week": acc.loc[a, "volume"] / max(np.abs(pos).max(), 1e-9), "in_R1": a in ring})
    to = pd.DataFrame(to)
    N["turnover_R1_median"] = round(to[to.in_R1]["turnover_whole_week"].median(), 1)
    N["turnover_others_median"] = round(to[~to.in_R1]["turnover_whole_week"].median(), 1)
    N["turnover_R1_rank_pct"] = round(float((to["turnover_whole_week"].rank(pct=True)[to.in_R1]).median()), 3)

    # flagged trades and accounts
    ft = []
    for k, mem in cases.items():
        T = df[df["buyer"].isin(mem) & df["seller"].isin(mem) & (df["buyer"] != df["seller"])]
        ft.append(T.assign(case=k))
    ft = pd.concat(ft)
    ft[["trade_id", "time_exchange", "price", "base_amount", "taker_side", "user_taker_id", "user_maker_id",
        "buyer", "seller", "dev_bps", "case"]].round({"dev_bps": 3}).to_csv(fd / "12_flagged_trades.csv", index=False)
    fa = []
    for k, mem in cases.items():
        for a in mem:
            T = ft[(ft["case"] == k) & ((ft["buyer"] == a) | (ft["seller"] == a))]
            fa.append({"account": a, "case": k, "flagged_trades": len(T), "flagged_volume": round(T["q"].sum(), 1),
                       "flagged_usd": round(T["usd"].sum(), 0), "account_volume": round(acc.loc[a, "volume"], 1),
                       "flagged_share_of_account_volume": round(T["q"].sum() / acc.loc[a, "volume"], 3),
                       "account_net_week": round(float(acc.loc[a, "net"]), 1),
                       "view1_counterparty_cluster": a in sum(groups.values(), []),
                       "view2_shares_profile_with_R1": bool(a in prof.index and prof.loc[a, "fingerprint_cluster"] == ring_fp.mode().iloc[0]),
                       "pair_screen_flag": bool(ps[(ps["flag"]) & ((ps["a"] == a) | (ps["b"] == a))].shape[0] > 0)})
    pd.DataFrame(fa).to_csv(fd / "13_flagged_accounts.csv", index=False)
    N["flagged_trades"] = len(ft)
    N["flagged_volume"] = round(ft["q"].sum(), 1)
    N["flagged_usd"] = round(ft["usd"].sum(), 0)
    N["flagged_share_market_volume"] = round(ft["q"].sum() / df["q"].sum(), 5)

    # other: individually flat accounts with large inventory swings (not wash, listed for context)
    big_flat = acc[acc["flat"] & (acc["volume"] >= 80000)].index
    oth = []
    for a in big_flat:
        T = df[(df["buyer"] == a) | (df["seller"] == a)]
        s = np.where(T["buyer"] == a, 1, -1)
        B, Sx = T[s > 0], T[s < 0]
        pos = np.cumsum(s * T["q"].values)
        oth.append({"account": a, "trades": len(T), "volume": round(acc.loc[a, "volume"], 1), "first": str(T["ts"].min()), "last": str(T["ts"].max()),
                    "taker_share": round((T["user_taker_id"] == a).mean(), 3), "max_abs_position": round(np.abs(pos).max(), 1),
                    "vwap_buy": round((B["usd"].sum() / B["q"].sum()), 4), "vwap_sell": round((Sx["usd"].sum() / Sx["q"].sum()), 4),
                    "median_abs_dev_bps": round(T["dev_bps"].abs().median(), 2), "counterparties": int(pd.concat([T["buyer"], T["seller"]]).nunique() - 1)})
    pd.DataFrame(oth).sort_values("volume", ascending=False).to_csv(fd / "14_other_large_flat_accounts.csv", index=False)
    N["flat_accounts_share"] = round(float(acc["flat"].mean()), 3)
    N["flat_accounts_share_300plus"] = round(float(acc.loc[acc["trades"] >= 300, "flat"].mean()), 3)

    # 5. other suspicious activity: synchronised one-sided taker orders (not wash trading)
    blk = sync.taker_blocks(df, CFG["sync_block_gap_s"])
    spr, hubs, n_big = sync.co_block_screen(blk, CFG)
    spr[spr["occasions"] >= CFG["sync_min_occasions"]].to_csv(fd / "15_sync_pair_screen.csv", index=False)
    sgroups = {f"S{i + 1}": g for i, g in enumerate(sync.components(spr))}
    snull = sync.shift_null(blk, CFG, rng, CFG["n_sync_null"])
    pd.Series(snull, name="flagged_pairs_shifted").to_csv(fd / "16_sync_null.csv", index=False)
    sgrid = sync.sensitivity(blk, CFG, sgroups, CFG["sync_grid_blocks"], CFG["sync_grid_hubs"])
    sgrid.to_csv(fd / "17_sync_sensitivity.csv", index=False)
    cards, eps, sblocks = [], [], []
    N["sync"] = {"big_blocks": n_big, "hubs": hubs, "flagged_pairs": int(spr["flag"].sum()),
                 "null_mean": round(float(snull.mean()), 2), "null_max": int(snull.max()),
                 "null_p": (1 + int((snull >= spr["flag"].sum()).sum())) / (1 + len(snull)), "groups": {}}
    for k, g in sgroups.items():
        card, summ = sync.group_card(df, acc, g, blk, CFG)
        x, ep = sync.joint_blocks(df, blk, g, CFG)
        cards.append(card.assign(group=k)); eps.append(ep.assign(group=k)); sblocks.append(x.assign(group=k))
        joint = ep[ep["n_accounts"] >= 2]
        summ["joint_episodes"] = joint.round({"base": 1, "quote": 2, "quote_cv": 4}).astype(str).to_dict("records")
        summ["grid_runs_fully_recovered"] = int((sgrid[f"{k}_members_recovered"] == len(g)).sum())
        summ["grid_runs_partly_recovered"] = int((sgrid[f"{k}_members_recovered"] >= 2).sum())
        summ["members_detail"] = card.to_dict("records")
        N["sync"]["groups"][k] = summ
    if sgroups:
        pd.concat(cards).to_csv(fd / "18_sync_group_members.csv", index=False)
        pd.concat(eps).round({"base": 1, "quote": 0, "quote_cv": 4}).to_csv(fd / "19_sync_group_episodes.csv", index=False)
    N["sync"]["grid_runs"] = len(sgrid)
    # pairs with opposite position flows (no direct trades)
    Fm = flows.minute_flows(df, CFG["flow_min_trades"])
    ids_f = Fm.columns.values
    Xf, actf = flows.prepare(Fm, CFG["flow_clip"], CFG["flow_trend_minutes"])
    fpairs, n_fpairs = flows.pair_correlations(Xf, actf, ids_f, flows.direct_mask(df, ids_f), CFG["flow_min_shared"], 50)
    dmask = flows.direct_mask(df, ids_f)
    fnull = flows.shift_null(Xf, actf, CFG["flow_min_shared"], rng, CFG["n_flow_null"], mask=dmask)
    fpairs["familywise_p"] = [(1 + int((fnull <= c).sum())) / (1 + len(fnull)) for c in fpairs["corr"]]
    fpairs.to_csv(fd / "30_flow_pairs.csv", index=False)
    pd.Series(fnull.round(4), name="most_negative_corr_shifted").to_csv(fd / "31_flow_null.csv", index=False)
    mflag = fpairs[fpairs["familywise_p"] <= CFG["flow_alpha"]]
    N["mirror"] = {"accounts": len(ids_f), "pairs_tested": n_fpairs, "flagged": mflag[["a", "b", "corr", "shared_minutes"]].to_dict("records"),
                   "next_best_corr": float(fpairs["corr"].iloc[len(mflag)]) if len(fpairs) > len(mflag) else None,
                   "next_best_p": float(fpairs["familywise_p"].iloc[len(mflag)]) if len(fpairs) > len(mflag) else None,
                   "null_q05": round(float(np.quantile(fnull, 0.05)), 4), "null_min": round(float(fnull.min()), 4),
                   "null_median": round(float(np.median(fnull)), 4), "null_runs": len(fnull),
                   "p": (1 + int((fnull <= fpairs["corr"].iloc[0]).sum())) / (1 + len(fnull)) if len(fpairs) else None}
    tev = sync.taker_events(df, CFG["mirror_min_order"])
    mdet, lags = [], []
    for r in mflag.itertuples():
        a, b = int(r.a), int(r.b)
        lp = flows.lag_profile(df, a, b, CFG["flow_max_lag_s"])
        lags.append(lp.assign(a=a, b=b))
        lead, follow = (a, b) if lp.loc[lp["lag_s"] > 0, "corr"].min() < lp.loc[lp["lag_s"] < 0, "corr"].min() else (b, a)
        lp2 = lp if lead == a else lp.assign(lag_s=-lp["lag_s"])
        mp = sync.mirror_pairs(tev, df, lead, follow, 0, CFG["mirror_window_s"], CFG["mirror_tol"])
        mdet.append(mp.assign(leader=lead, follower=follow))
        acts = {}
        for x in (lead, follow):
            T = df[(df["buyer"] == x) | (df["seller"] == x)]
            acts[x] = {"trades": len(T), "taker_share": round(float((T["user_taker_id"] == x).mean()), 3),
                       "orders_ge_min": int((tev["user_taker_id"] == x).sum()),
                       "net": round(float(T.loc[T["buyer"] == x, "q"].sum() - T.loc[T["seller"] == x, "q"].sum()), 1),
                       "first": str(T["ts"].min()), "last": str(T["ts"].max())}
        best = lp2.loc[lp2["corr"].idxmin()]
        if not len(mp):
            N["mirror"][f"{lead}_{follow}"] = {"leader": lead, "follower": follow, "matched_orders": 0,
                                               "lag_profile_min_corr": float(best["corr"]), "lag_profile_min_at_s": int(best["lag_s"])}
            continue
        N["mirror"][f"{lead}_{follow}"] = {
            "leader": lead, "follower": follow, "lag_profile_min_corr": float(best["corr"]), "lag_profile_min_at_s": int(best["lag_s"]),
            "lag_profile_nonzero": lp2[lp2["corr"].abs() >= 0.01].set_index("lag_s")["corr"].to_dict(),
            "matched_orders": len(mp), "lag_min": float(mp["lag_s"].min()), "lag_median": float(mp["lag_s"].median()), "lag_max": float(mp["lag_s"].max()),
            "buy_first": int((mp["side_a"] == "BUY").sum()), "size_min": float(mp["q_a"].min()), "size_max": float(mp["q_a"].max()),
            "legs_base": round(float(mp["q_a"].sum() + mp["q_b"].sum()), 1), "pair_cash_quote": round(float(mp["pair_cash_quote"].sum()), 1),
            "second_leg_bps_median": float(mp["second_leg_bps"].median()), "shared_maker_share": round(float(mp["shared_maker"].mean()), 3),
            "by_day": mp.groupby(pd.to_datetime(mp["ts_a"]).dt.date).size().rename(str).to_dict(),
            "direct_trades": int((df["buyer"].isin([a, b]) & df["seller"].isin([a, b])).sum()),
            "accounts": {str(k): v for k, v in acts.items()}}
    if mdet:
        pd.concat(lags).to_csv(fd / "32_flow_lag_profile.csv", index=False)
        pd.concat(mdet).to_csv(fd / "33_mirror_legs.csv", index=False)
    # check: the same screen with correlations over co-active minutes only (own generator, so the main
    # random stream is unchanged)
    cpairs, _ = flows.pair_correlations(Xf, actf, ids_f, flows.direct_mask(df, ids_f), CFG["flow_min_shared"], 5, coactive=True)
    cnull = flows.shift_null(Xf, actf, CFG["flow_min_shared"], np.random.default_rng(CFG["seed"] + 1), CFG["n_flow_null"], coactive=True, mask=dmask)
    cpairs.to_csv(fd / "30b_flow_pairs_coactive.csv", index=False)
    N["mirror"]["coactive_check"] = {"top": cpairs.head(3).to_dict("records"),
                                     "null_median": round(float(np.median(cnull)), 4), "null_min": round(float(cnull.min()), 4),
                                     "p_top": (1 + int((cnull <= cpairs["corr"].iloc[0]).sum())) / (1 + len(cnull)) if len(cpairs) else None}
    print("flow pairs:", N["mirror"]["flagged"], "next", N["mirror"]["next_best_corr"], "null min", N["mirror"]["null_min"], "p", N["mirror"]["p"])
    print("sync groups:", sgroups, "null mean", N["sync"]["null_mean"], "p", N["sync"]["null_p"])

    # 6. standard market-health checks: recurring clips, second of minute, Benford KS, size tail
    rs = clips.recurring_sizes(df, CFG["clip_top_sizes"])
    rs.to_csv(fd / "20_recurring_sizes.csv", index=False)
    ca = clips.clip_accounts(df, CFG["clip_min_trades"], CFG["clip_min_share"], CFG["clip_one_sided"])
    cpx = []
    for a in ca["account"]:
        T = df[(df["buyer"] == a) | (df["seller"] == a)]
        cp = pd.Series(np.where(T["buyer"] == a, T["seller"], T["buyer"])).value_counts()
        pl = ps[(ps["a"] == a) | (ps["b"] == a)]["lift_trades"]
        cpx.append({"counterparties": len(cp), "top_counterparty": int(cp.index[0]), "top_counterparty_share": round(cp.iloc[0] / len(T), 3),
                    "max_pair_lift_tested": round(float(pl.max()), 2) if len(pl) else np.nan,
                    "flagged_pairs": int(ps[ps["flag"] & ((ps["a"] == a) | (ps["b"] == a))].shape[0])})
    ca = pd.concat([ca.reset_index(drop=True), pd.DataFrame(cpx)], axis=1)
    ca.to_csv(fd / "21_clip_accounts.csv", index=False)
    som = clips.second_of_minute(df)
    som.round(4).to_csv(fd / "22_second_of_minute.csv", index=False)
    ks = clips.benford_ks({"R1 internal": inner_r1, "pair 58 / 8240": pair_tr, "rest of market": rest_all})
    ks.to_csv(fd / "23_benford_ks.csv", index=False)
    tail = clips.tail_by_day(df, CFG["hill_k"])
    tail.to_csv(fd / "24_size_tail_by_day.csv", index=False)
    top2 = som.sort_values("share", ascending=False).head(2)
    N["dni"] = {"recurring_sizes_top5": rs.head(5).to_dict("records"),
                "clip_accounts": len(ca), "clip_accounts_one_sided": int((ca["reading"] != "two-sided").sum()),
                "clip_accounts_two_sided": ca.loc[ca["reading"] == "two-sided", "account"].tolist(),
                "clip_two_sided_top_counterparties": sorted(set(ca.loc[ca["reading"] == "two-sided", "top_counterparty"].tolist())),
                "clip_two_sided_max_top_cp_share": float(ca.loc[ca["reading"] == "two-sided", "top_counterparty_share"].max()),
                "clip_two_sided_max_pair_lift": float(ca.loc[ca["reading"] == "two-sided", "max_pair_lift_tested"].max()),
                "clip_accounts_flagged_pairs": int(ca["flagged_pairs"].sum()),
                "clip_accounts_in_flagged_cases": sorted(set(ca["account"]) & set(sum(cases.values(), []))),
                "second_uniform_share": round(1 / 60, 4), "second_max_share": round(float(som["share"].max()), 4),
                "second_min_share": round(float(som["share"].min()), 4),
                "second_top2": top2[["second", "share", "taker_buy_share", "top_excess_account", "top_excess_trades"]].round(4).to_dict("records"),
                "benford_ks": ks.to_dict("records"),
                "hill_by_day": {str(r.day): r.hill_tail_exponent for r in tail.itertuples()}}
    oth = som[~som["second"].isin(top2["second"])]
    N["dni"]["second_other_taker_buy_share"] = round(float((oth["taker_buy_share"] * oth["trades"]).sum() / oth["trades"].sum()), 3)
    bot = int(top2["top_excess_account"].iloc[0])
    T = df[(df["buyer"] == bot) | (df["seller"] == bot)]
    N["dni"]["second_top_account"] = {"account": bot, "trades": len(T), "share_on_top2_seconds": round(float(T["ts"].dt.second.isin(top2["second"]).mean()), 3),
                                      "buy_share": round(float((T["buyer"] == bot).mean()), 3), "median_gap_s": float(T["ts"].diff().dt.total_seconds().median()),
                                      "first": str(T["ts"].min()), "last": str(T["ts"].max())}
    print("dni: clip accounts", len(ca), "two-sided", N["dni"]["clip_accounts_two_sided"])

    # 7. published detectors as cross checks
    sc, passes = literature.scc_counts(df)
    for k, mem in cases.items():
        sc[f"overlap_{k}"] = sc["members"].map(lambda m: len(set(m) & set(mem)))
    cut = CFG["vw_min_count"]
    cand = sc[sc["count"] >= cut]
    sc.assign(members=sc["members"].map(lambda m: " ".join(map(str, m)) if len(m) <= 40 else f"{len(m)} accounts")).to_csv(fd / "25_scc_counts.csv", index=False)
    vm = literature.volume_matching(df, cand, CFG["vw_windows"], CFG["vw_margin"])
    vm["candidate_members"] = vm["candidate"].map(lambda i: " ".join(map(str, sc.loc[i, "members"])))
    vm[["trade_id", "ts", "price", "q", "buyer", "seller", "candidate_members", "window"]].to_csv(fd / "26_volume_matching.csv", index=False)
    vm_given = literature.volume_matching(df, pd.DataFrame({"members": [tuple(cases["R1"])]}), CFG["vw_windows"], CFG["vw_margin"])
    net_in = literature.internal_netting(df, cases["R1"])
    net_null = literature.netting_null(df, cases["R1"], rng, CFG["n_netting_sims"])
    net_in.drop(columns="ratio_raw").to_csv(fd / "27_r1_internal_netting.csv", index=False)
    x0 = literature.closure_score(df, CFG["nw_c"])
    xs, iters = literature.network_score(df, x0, CFG["nw_rho"], CFG["nw_tol"])
    pd.DataFrame({"account": xs.index, "x0": x0.round(4).values, "score": xs.round(4).values}).to_csv(fd / "28_network_scores.csv", index=False)
    nf, _ = literature.score_flags(df, xs, CFG["nw_thetas"])
    nf.to_csv(fd / "29_network_score_flags.csv", index=False)
    by = vm.groupby("candidate_members")
    obs_max = float(net_in["ratio_raw"].max())
    N["literature"] = {
        "scc_passes": passes, "scc_distinct": len(sc), "scc_cut_count": float(cut), "scc_candidates": len(cand),
        "scc_top5": sc.head(5).assign(members=sc["members"].map(lambda m: " ".join(map(str, m)))).drop(columns="size").to_dict("records"),
        "scc_P1_rank": int(sc.index[sc["members"].map(lambda m: set(m) == set(cases["P1"]))][0]) + 1 if (sc["members"].map(lambda m: set(m) == set(cases["P1"]))).any() else None,
        "scc_R1_alone_ever": bool(sc["members"].map(lambda m: set(m) == set(cases["R1"])).any()),
        "scc_smallest_containing_R1": int(sc[sc["overlap_R1"] == len(cases["R1"])]["size"].min()),
        "vm_matched": {k: {"trades": len(g), "base": round(float(g["q"].sum()), 1), "by_window": g.groupby("window").size().to_dict()} for k, g in by},
        "vm_R1_given_matched_trades": len(vm_given), "R1_internal_trades": int((df["buyer"].isin(cases["R1"]) & df["seller"].isin(cases["R1"])).sum()),
        "R1_internal_net_abs_max": float(net_in["internal_net"].abs().max()), "R1_internal_mean_size": float(net_in["mean_trade_size"].iloc[0]),
        "R1_net_over_internal_max": round(obs_max, 6), "R1_net_over_internal_median": round(float(net_in["ratio_raw"].median()), 6),
        "netting_null_median": round(float(np.median(net_null)), 4), "netting_null_min": round(float(net_null.min()), 4),
        "netting_null_p": (1 + int((net_null <= obs_max).sum())) / (1 + len(net_null)),
        "nw_iterations": iters, "nw_score_quantiles": xs.quantile([0.5, 0.9, 0.99]).round(3).to_dict(),
        "nw_R1": xs.reindex(cases["R1"]).round(3).tolist(), "nw_R1_x0": x0.reindex(cases["R1"]).round(3).tolist(),
        "nw_P1": xs.reindex(cases["P1"]).round(3).tolist(), "nw_makers_6233_10416": xs.reindex([6233, 10416]).round(3).tolist(),
        "nw_flags": nf.to_dict("records"),
    }
    t_mm = df[df["buyer"].isin([6233, 10416]) & df["seller"].isin([6233, 10416])]
    N["literature"]["makers_6233_10416_trades"] = len(t_mm)
    N["literature"]["makers_6233_10416_taker_6233_share"] = round(float((t_mm["user_taker_id"] == 6233).mean()), 3)
    print("literature: SCC candidates", len(cand), "VM matched", {k: v["trades"] for k, v in N["literature"]["vm_matched"].items()},
          "R1 netting p", N["literature"]["netting_null_p"])

    # figures
    xy = TSNE(2, random_state=CFG["seed"], init="pca", perplexity=30).fit_transform(Z)
    is_ring = np.isin(U, ring)
    is_pair = np.isin(U, sum(pair_cases.values(), []))
    figures.embedding_map(xy, is_ring, is_pair, figd / "01_counterparty_embedding.png")
    top_out = acc.drop(ring).sort_values("volume", ascending=False).index[:10]
    sel = ix[list(ring) + list(top_out)].values
    figures.lift_heatmap((pm.O_q[np.ix_(sel, sel)] + 1) / (pm.E_q[np.ix_(sel, sel)] + 1), [str(a) for a in list(ring) + list(top_out)], len(ring), figd / "02_lift_heatmap.png")
    figures.null_plot(null_int, r1["internal_volume"], nulls["max_median_internal_share"].values, r1["internal_share_median_member"], figd / "03_null.png")
    figures.fingerprint_map(Zf, prof.index.isin(ring), prof.index.isin(look), figd / "04_behaviour_profiles.png")
    X = ext_r1.sort_values("ts")
    cum = np.cumsum(np.where(X["buyer"].isin(ring), 1, -1) * X["q"].values)
    figures.flatness_plot(X["ts"].values, cum, sims, figd / "05_R1_flatness.png")
    figures.netting_plot(net_in, net_null, figd / "11_R1_internal_netting.png")
    figures.digit_plot(dig, figd / "06_size_last_digit.png")
    if "P1" in Pt:
        figures.pair_plot(Pt["P1"], pair_cases["P1"][0], figd / "07_pair_timer.png")
    hv = df.groupby(df["ts"].dt.floor("h"))["q"].sum()
    hr = pd.DataFrame({"R1": inner_r1.groupby(inner_r1["ts"].dt.floor("h"))["q"].sum(),
                       "P1": pair_tr.groupby(pair_tr["ts"].dt.floor("h"))["q"].sum()}).reindex(hv.index).fillna(0).div(hv.replace(0, np.nan), axis=0).fillna(0)
    figures.timeline_plot(hr, figd / "08_timeline.png")
    px = df.set_index("ts")["price"].resample("5min").last().dropna()
    figures.second_plot(som, figd / "10_second_of_minute.png")
    if lags:
        figures.flow_pair_plot(fnull, float(mflag["corr"].iloc[0]), lp2, f"M1 {lead} / {follow}", figd / "12_M1_flows.png")
    if sblocks:
        figures.sync_plot(px, pd.concat(sblocks), figd / "09_sync_blocks.png")

    with open(fd / "numbers.json", "w") as f:
        json.dump(N, f, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    with open(fd / "config_used.json", "w") as f:
        json.dump(CFG, f, indent=1)
    print("done")


if __name__ == "__main__":
    main()
