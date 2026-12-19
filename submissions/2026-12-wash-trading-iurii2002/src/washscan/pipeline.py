"""End-to-end run of plan.md: Stage 1 -> Stage 2 -> Stage 3 -> Stage 4 -> findings/ + report/."""
from __future__ import annotations

import json
import os
import re
import time

import numpy as np
import pandas as pd

from . import figures, report
from .config import Config
from .data import account_table, load_trades
from .indicators import Tape
from .review import review_summary, review_table
from .stage1 import counterparty_map, expected_pairs, focus_universe, funnel, over_represented, pair_key
from .stage2 import (PermutationNull, a2_candidates, a3_groups, describe_case, perm_p, self_trades,
                     strong_lift, within_keys)
from .stage3 import control_groups, core_tests, legit_checks, mm_profile, supporting, verdict

VERDICT_RANK = {"flagged": 0, "monitor": 1, "cleared": 2}


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def run(data_path: str, out_dir: str, cfg: Config) -> dict:
    cfg.check()
    fdir = os.path.join(out_dir, "findings")
    rdir = os.path.join(out_dir, "report")
    gdir = os.path.join(rdir, "figures")
    for d in (fdir, rdir, gdir):
        os.makedirs(d, exist_ok=True)
    cfg.dump(os.path.join(fdir, "config_used.json"))

    # ------------------------------------------------------------------ load
    log("loading " + data_path)
    df, meta = load_trades(data_path, cfg)
    ids = meta["orig_ids"]
    n_acc = len(ids)
    if not len(df):
        raise SystemExit(f"no valid trades in {data_path}: all {meta['qc']['rows_in']} rows failed validation "
                         f"(time, price, qty, side or account id); check the col_* names in the config")
    oid = lambda x: ids[np.asarray(x, dtype=int)]          # internal code -> original id
    acc = account_table(df)
    qc = meta["qc"]
    log(f"{qc['rows_used']:,} trades, {n_acc:,} accounts, {qc['t_start']} .. {qc['t_end']}")

    # ------------------------------------------------------------------ Stage 1
    universe = focus_universe(acc, cfg.universe_cut)
    log(f"focus universe {cfg.universe_cut:.0%}: {len(universe)} accounts")
    log("counterparty map + expected volume under random matching")
    exp_pairs = expected_pairs(df, n_acc)
    cmap = counterparty_map(df, acc, n_acc, exp_pairs)
    tested = over_represented(cmap, universe, cfg)
    fun, sus = funnel(acc, universe, tested, cfg)
    log(f"suspects: {len(sus)}")
    uni_set = set(universe)
    both_in = cmap.a.isin(uni_set) & cmap.b.isin(uni_set)
    qc["universe_accounts"] = len(universe)
    qc["universe_trade_coverage_both_sides"] = float(cmap.qty[both_in].sum() / df.qty.sum())

    # sensitivity: one parameter at a time
    sens, sens_sets = [], []
    base = set(sus.index)
    for cut in sorted({cfg.universe_cut, *cfg.universe_sensitivity}, reverse=True):
        u = focus_universe(acc, cut)
        t = over_represented(cmap, u, cfg)
        for lift in cfg.lift_sensitivity:
            t2 = t if lift == cfg.min_lift else over_represented(cmap, u, cfg, min_lift=lift)
            for ex in cfg.excess_share_sensitivity:
                _, s = funnel(acc, u, t2, cfg, min_excess=ex)
                sens.append({"universe_cut": cut, "universe_accounts": len(u), "min_lift": lift,
                             "min_excess_share": ex, "suspects": len(s),
                             "overlap_with_base": len(base & set(s.index)),
                             "base_suspects_missing": len(base - set(s.index))})
                sens_sets.append(set(s.index))
    sens = pd.DataFrame(sens)

    # ------------------------------------------------------------------ Stage 2
    a1_summary, a1 = self_trades(df)
    log(f"A1 self-trades: {a1_summary['self_trades']}")
    cands = a2_candidates(tested, sus.index, cfg)
    groups, G = a3_groups(cands, cfg)
    log(f"A2 candidate pairs: {len(cands)} (mutual {int(cands.mutual.sum())}); A3 groups: {len(groups)}")

    is_mm = mm_profile(acc, cfg)
    case_list = []   # (case_id, kind, members)
    for r in cands[cands.mutual].itertuples():
        case_list.append((f"P{len(case_list) + 1:03d}", "pair", [int(r.a), int(r.b)]))
    for i, g in enumerate(groups):
        case_list.append((f"G{i + 1:03d}", "group", g))
    # controls: largest market makers with their top partners, and random groups
    ref_sizes = [len(g) for g in groups] or [3]
    ref_vols = [float(acc.qty.reindex(g).median()) for g in groups] or [float(acc.qty.loc[universe].median())]
    for j, (kind, mem) in enumerate(control_groups(acc, universe, ref_sizes, ref_vols, is_mm, cfg)):
        if kind == "control_mm":
            m = mem[0]
            p = cmap[(cmap.a == m) | (cmap.b == m)].sort_values("qty", ascending=False)
            partners = [int(x) for x in np.where(p.a == m, p.b, p.a)[:2]]
            case_list.append((f"CM{j + 1:02d}", "pair", [m, partners[0]]))
            case_list.append((f"CG{j + 1:02d}", "group", sorted([m] + partners)))
        else:
            case_list.append((f"CR{j + 1:02d}", "group", mem))

    if not case_list:
        # no candidate and no control can be formed: the tape is too thin for the method to say anything
        raise SystemExit(f"no case to test: the tape gives no candidate pair or group and no control group "
                         f"(too few accounts with >= {cfg.min_account_trades} trades). "
                         f"Lower min_account_trades in a --config file.")

    # permutation null over every pair key any case needs
    keys = np.unique(np.concatenate([within_keys(m, n_acc) for _, _, m in case_list]))
    log(f"permutation null: {cfg.n_permutations} shuffles over {len(keys)} pair keys")
    pn = PermutationNull(df, n_acc, cfg.seed)
    null = pn.pair_volumes(keys, cfg.n_permutations)
    obs_key = cmap.qty.reindex(keys).fillna(0.0).to_numpy()
    # expectations come from every pair random matching can produce: a group pair that never traded
    # still has expected volume, and leaving it out would inflate the group's lift
    exp_key = exp_pairs.ev.reindex(keys).fillna(0.0).to_numpy()
    trd_key = cmap.trades.reindex(keys).fillna(0.0).to_numpy()
    expn_key = exp_pairs.en.reindex(keys).fillna(0.0).to_numpy()

    # ------------------------------------------------------------------ Stage 2 + 3 per case
    tp = Tape(df, n_acc)
    cases, masks = [], {}
    log(f"describing {len(case_list)} cases")
    for cid, kind, mem in case_list:
        c, mask = describe_case(tp, mem, acc, cfg, kind)
        idx = np.searchsorted(keys, within_keys(mem, n_acc))
        obs, nl = obs_key[idx].sum(), null[:, idx].sum(axis=1)
        c["case_id"] = cid
        c["is_control"] = cid.startswith("C")
        c["perm_p"] = perm_p(obs, nl)
        c["perm_null_mean_qty"] = float(nl.mean())
        c["lift_perm"] = float(obs / nl.mean()) if nl.mean() > 0 else np.inf
        c["exp_qty"] = float(exp_key[idx].sum())
        c["lift"] = float(obs / c["exp_qty"]) if c["exp_qty"] > 0 else np.inf
        en = expn_key[idx].sum()
        c["lift_trades"] = float(trd_key[idx].sum() / en) if en > 0 else np.inf
        c["lift_strong"] = float(strong_lift(c["lift"], c["lift_trades"], cfg))
        c.update(core_tests(c, cfg))
        c.update(legit_checks(c, acc, is_mm, cfg))
        c.update(supporting(c, cfg))
        c["verdict"], c["reason"] = verdict(c, cfg)
        cases.append(c)
        masks[cid] = mask

    cases_df = pd.DataFrame(cases)
    real = cases_df[~cases_df.is_control].copy()
    ctrl = cases_df[cases_df.is_control].copy()
    # pairs whose two accounts both belong to a group case
    grp = real[real.kind == "group"]
    real["part_of_group"] = [
        " ".join(g.case_id for g in grp.itertuples() if set(r.members) <= set(g.members)) if r.kind == "pair" else ""
        for r in real.itertuples()]
    # does the sensitivity grid keep the accounts finally flagged as wash?
    wash_acc = {m for r in real[real.verdict == "flagged"].itertuples() for m in r.members}
    sens["flagged_wash_accounts"] = len(wash_acc)
    sens["flagged_wash_accounts_still_suspect"] = [len(wash_acc & st) for st in sens_sets]
    log("verdicts: " + json.dumps(real.verdict.value_counts().to_dict()) +
        " | controls flagged: %d/%d" % ((ctrl.verdict == "flagged").sum(), len(ctrl)))

    # ------------------------------------------------------------------ outputs
    ctrl["part_of_group"] = ""
    out = write_findings(fdir, df, acc, universe, cmap, tested, fun, sus, sens, a1_summary, a1, cands,
                         real, ctrl, masks, is_mm, qc, oid, cfg)
    # trade-level review files for every flagged case
    rdir_cases = os.path.join(fdir, "case_reviews")
    os.makedirs(rdir_cases, exist_ok=True)
    # remove case files of an earlier run, so the folder always matches the current verdicts
    for f in os.listdir(rdir_cases):
        if re.fullmatch(r"[PG]\d{3}_trades\.csv", f):
            os.remove(os.path.join(rdir_cases, f))
    summaries = []
    for r in real[real.verdict != "cleared"].itertuples():
        t = review_table(df, r.members, oid)
        t.to_csv(os.path.join(rdir_cases, f"{r.case_id}_trades.csv"), index=False)
        summaries.append({"case_id": r.case_id, "verdict": r.verdict, **review_summary(t)})
    out["reviews"] = pd.DataFrame(summaries)
    out["reviews"].to_csv(os.path.join(rdir_cases, "summary.csv"), index=False)
    figs = figures.make_all(gdir, df, acc, universe, tested, fun, sus, cands, G, real, ctrl, masks, oid, cfg)
    report.write(os.path.join(rdir, "REPORT_auto.md"), qc, fun, sus, sens, a1_summary, cands, real, ctrl,
                 out, figs, oid, cfg)
    log("done -> " + out_dir)
    return {"qc": qc, "cases": real, "controls": ctrl}


def _map_keys(d: dict, oid) -> dict:
    return {str(oid([k])[0]): (round(v, 4) if isinstance(v, float) else v) for k, v in d.items()}


def write_findings(fdir, df, acc, universe, cmap, tested, fun, sus, sens, a1_summary, a1, cands, real, ctrl,
                   masks, is_mm, qc, oid, cfg):
    Q = cfg.quote_label.lower()
    pd.Series(qc).to_frame("value").to_csv(os.path.join(fdir, "00_data_quality.csv"))

    a = acc.copy()
    a["in_universe"] = a.index.isin(universe)
    a["mm_profile"] = is_mm.reindex(a.index).fillna(False)
    ex = sus[["excess_qty", "excess_share", "n_partners"]]
    from .stage1 import excess_share
    exall = excess_share(tested, acc)
    a = a.join(exall[["excess_qty", "excess_share", "n_partners"]])
    a["suspect"] = a.index.isin(sus.index)
    a.insert(0, "account", oid(a.index))
    a = a.rename(columns={"qty": "volume_base", "quote": f"volume_{Q}"})
    a[a.in_universe | a.suspect].to_csv(os.path.join(fdir, "01_accounts.csv"), index=False)

    def pairs_out(p):
        p = p.copy()
        p.insert(0, "account_a", oid(p.a))
        p.insert(1, "account_b", oid(p.b))
        p = p.drop(columns=["a", "b", "signed"], errors="ignore")
        return p.rename(columns={"qty": "volume_base", "quote": f"volume_{Q}", "exp_qty": "expected_volume_base"})

    pairs_out(cmap[cmap.trades >= 2]).to_csv(os.path.join(fdir, "02_counterparty_map.csv.gz"), index=False)
    pairs_out(tested).to_csv(os.path.join(fdir, "03_partner_tests.csv"), index=False)
    fun.to_csv(os.path.join(fdir, "04_funnel.csv"), index=False)
    s = sus.copy()
    s["partners"] = s.partners.apply(lambda l: " ".join(map(str, oid(l))))
    s.insert(0, "account", oid(s.index))
    s = s.rename(columns={"qty": "volume_base", "quote": f"volume_{Q}"})
    s.to_csv(os.path.join(fdir, "05_suspects.csv"), index=False)
    sens.to_csv(os.path.join(fdir, "06_sensitivity.csv"), index=False)
    a1o = a1.copy()
    if len(a1o):
        a1o["taker"] = oid(a1o.taker)
    pd.Series(a1_summary).to_frame("value").to_csv(os.path.join(fdir, "07_a1_self_trades_summary.csv"))
    a1o.to_csv(os.path.join(fdir, "07_a1_self_trades_by_account.csv"), index=False)
    c = pairs_out(cands)
    c.to_csv(os.path.join(fdir, "08_a2_candidate_pairs.csv"), index=False)

    def cases_out(cs):
        cs = cs.copy()
        cs["members"] = cs.members.apply(lambda m: " ".join(map(str, oid(m))))
        for col in ("inside_share_by_member", "net_by_member", "rt_pnl_quote_by_member",
                    "rt_pnl_bps_by_member", "member_counterparties", "member_maker_share"):
            if col in cs:
                cs[col] = cs[col].apply(lambda d: json.dumps(_map_keys(d, oid)) if isinstance(d, dict) else "")
        cs["fp_hub_members"] = cs.fp_hub_members.apply(lambda m: " ".join(map(str, oid(m))) if m else "")
        cs = cs.rename(columns={"qty": "volume_base", "quote": f"volume_{Q}"})
        first = ["case_id", "kind", "verdict", "reason", "part_of_group", "members", "size", "trades", "volume_base", f"volume_{Q}",
                 "lift", "lift_trades", "lift_strong", "lift_perm", "perm_p", "inside_share_median", "inside_share_min", "net_max",
                 "n_supporting"]
        return cs[first + [x for x in cs.columns if x not in first]]

    co = cases_out(real)
    co[co.kind == "pair"].to_csv(os.path.join(fdir, "09_a2_pair_cases.csv"), index=False)
    co[co.kind == "group"].to_csv(os.path.join(fdir, "10_a3_group_cases.csv"), index=False)
    cases_out(ctrl).to_csv(os.path.join(fdir, "11_controls.csv"), index=False)
    co.sort_values(["verdict", f"volume_{Q}"], key=lambda s: s.map(VERDICT_RANK) if s.name == "verdict" else -s
                   ).to_csv(os.path.join(fdir, "12_case_verdicts.csv"), index=False)

    # flagged trades: strongest verdict per trade
    rows = []
    for r in real[real.verdict != "cleared"].itertuples():
        idx = np.flatnonzero(masks[r.case_id])
        rows.append(pd.DataFrame({"row": idx, "case_id": r.case_id, "verdict": r.verdict}))
    if rows:
        ft = pd.concat(rows)
        ft["rank"] = ft.verdict.map(VERDICT_RANK)
        ft = ft.sort_values(["rank", "case_id"])
        ft = ft.groupby("row").agg(case_id=("case_id", lambda s: " ".join(sorted(set(s)))),
                                   verdict=("verdict", "first")).reset_index()
        t = df.iloc[ft.row.to_numpy()][["trade_id", "time", "price", "qty", "quote", "side", "taker", "maker"]].copy()
        t["taker"] = oid(t.taker)
        t["maker"] = oid(t.maker)
        t["case_id"] = ft.case_id.to_numpy()
        t["verdict"] = ft.verdict.to_numpy()
        t = t.rename(columns={"qty": "volume_base", "quote": f"volume_{Q}"}).sort_values("time")
    else:
        t = pd.DataFrame(columns=["trade_id", "time", "price", "volume_base", f"volume_{Q}", "side", "taker", "maker",
                                  "case_id", "verdict"])
    t.to_csv(os.path.join(fdir, "13_flagged_trades.csv"), index=False)

    # flagged accounts
    acc_rows = []
    for r in real[real.verdict != "cleared"].itertuples():
        for m in r.members:
            acc_rows.append({"acc": m, "case_id": r.case_id, "verdict": r.verdict,
                             "case_qty": r.inside_share_by_member[m] * acc.qty[m]})
    if acc_rows:
        fa = pd.DataFrame(acc_rows)
        fa["rank"] = fa.verdict.map(VERDICT_RANK)
        fa = fa.sort_values("rank").groupby("acc").agg(
            verdict=("verdict", "first"), cases=("case_id", lambda s: " ".join(sorted(set(s))))).reset_index()
        tt = t[["taker", "maker", "volume_base", f"volume_{Q}", "verdict"]]
        wv = []
        for r in fa.itertuples():
            o = oid([r.acc])[0]
            sel = (tt.taker == o) | (tt.maker == o)
            wv.append((tt.volume_base[sel].sum(), tt[f"volume_{Q}"][sel].sum()))
        fa["flagged_volume_base"] = [x[0] for x in wv]
        fa[f"flagged_volume_{Q}"] = [x[1] for x in wv]
        fa = fa.join(acc[["qty", "quote", "trades", "n_counterparties", "maker_share", "net_ratio"]], on="acc")
        fa["flagged_share_of_account_volume"] = fa.flagged_volume_base / fa.qty
        fa.insert(0, "account", oid(fa.acc))
        fa = fa.drop(columns=["acc"]).rename(columns={"qty": "volume_base", "quote": f"volume_{Q}"})
        fa = fa.sort_values(["verdict", "flagged_volume_base"],
                            key=lambda s: s.map(VERDICT_RANK) if s.name == "verdict" else -s)
    else:
        fa = pd.DataFrame(columns=["account", "verdict", "cases", "flagged_volume_base", f"flagged_volume_{Q}",
                                   "volume_base", f"volume_{Q}", "trades", "n_counterparties", "maker_share",
                                   "net_ratio", "flagged_share_of_account_volume"])
    fa.to_csv(os.path.join(fdir, "14_flagged_accounts.csv"), index=False)
    return {"flagged_trades": t, "flagged_accounts": fa, "cases_out": co}
