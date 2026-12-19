"""Stage 3 (plan §7): false-positive checks and control groups; Stage 4 (§8) verdicts."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import Config


# ------------------------------------------------------------------ account profile
def mm_profile(acc: pd.DataFrame, cfg: Config) -> pd.Series:
    """Market-maker profile: many counterparties, mostly maker, active most of the week."""
    return ((acc.n_counterparties >= cfg.mm_min_counterparties)
            & (acc.maker_share >= cfg.mm_min_maker_share)
            & (acc.active_hours_share >= cfg.mm_min_active_hours_share))


def legit_checks(case: dict, acc: pd.DataFrame, is_mm: pd.Series, cfg: Config) -> dict:
    """Legitimate explanations that may fit a case (each True = explanation fits)."""
    m = case["members"]
    out = {}
    # one-off transfer: a handful of trades, one direction
    out["fp_one_off_transfer"] = bool(case["trades"] <= cfg.one_off_max_trades
                                      and case.get("net_max", 0) >= cfg.one_off_min_net)
    # hub dependence: a market-maker-profile member for which the case is a small part of its book
    hubs = [x for x in m if is_mm.get(x, False) and case["inside_share_by_member"][x] < cfg.pair_min_share]
    out["fp_hub_members"] = hubs
    out["fp_hub_dependence"] = bool(hubs)
    # all members look like market makers trading with everyone
    out["fp_all_market_makers"] = bool(all(is_mm.get(x, False) for x in m))
    # positions held / directional: members are not flat inside the case
    out["fp_directional"] = bool(case.get("net_max", 0) > cfg.max_net)
    # churning against many unrelated counterparties rather than against each other
    out["outside_share_median"] = float(1 - case["inside_share_median"])
    out["member_counterparties"] = {int(x): int(acc.n_counterparties.get(x, 0)) for x in m}
    out["member_maker_share"] = {int(x): round(float(acc.maker_share.get(x, np.nan)), 3) for x in m}
    return out


def supporting(case: dict, cfg: Config) -> dict:
    """Supporting wash indicators (each True = looks like wash)."""
    s = {}
    s["ind_standard_sizes"] = bool(case.get("modal_size_share", 0) >= cfg.std_size_min_share
                                   and case.get("modal_size_ratio", 0) >= cfg.std_size_min_ratio)
    s["ind_round_trips"] = bool(case.get("rt_matched_share", 0) >= cfg.rt_min_matched
                                and case.get("rt_median_hold_s", np.inf) <= cfg.rt_max_hold_s
                                and case.get("rt_median_abs_member_pnl_bps", np.inf) <= cfg.rt_max_abs_bps)
    s["ind_scripted_timing"] = bool(case.get("modal_second_ratio", 0) >= cfg.timing_modal_second_ratio
                                    or case.get("interval_cv", np.inf) <= cfg.timing_max_cv)
    s["ind_at_prevailing_price"] = bool(case.get("price_median_abs_dev_bps", np.inf)
                                        <= cfg.price_max_ratio * case.get("market_baseline_dev_bps", 0) + 1e-9)
    s["ind_mirror_sizes"] = bool(case.get("mirror_share", 0) >= 0.5)
    s["ind_cycles"] = bool(case.get("cycles3", 0) >= cfg.min_cycles)
    s["n_supporting"] = int(sum(v for k, v in s.items() if k.startswith("ind_")))
    return s


def core_tests(case: dict, cfg: Config) -> dict:
    c = {}
    c["t_significant"] = bool(case.get("perm_p", 1) < cfg.perm_alpha)
    c["t_flat"] = bool(case.get("net_max", 1) <= cfg.max_net)
    if case["kind"] == "pair":
        c["t_against_chance"] = bool(case.get("lift_strong", 0) >= cfg.strong_lift
                                     and case["trades"] >= cfg.min_pair_trades)
        c["t_dependence"] = bool(case["inside_share_min"] >= cfg.pair_min_share)
    else:
        c["t_against_chance"] = bool(case.get("lift_perm", 0) >= cfg.strong_lift)
        c["t_dependence"] = bool(case["inside_share_median"] >= cfg.group_min_inside_share)
        # plan A3: the group as a whole is also flat against the rest of the market.
        # A group with no outside trades has nothing to be net against, so it passes.
        r = case.get("outside_net_ratio", np.nan)
        c["t_flat_vs_market"] = bool(r <= cfg.max_net) if pd.notna(r) else case.get("outside_qty", 0) == 0
    c["core_pass"] = all(c.values())
    return c


def verdict(case: dict, cfg: Config) -> tuple[str, str]:
    """§8: flagged (for review as likely wash trading) / monitor / cleared, with the reason."""
    legit = [k[3:] for k in ("fp_one_off_transfer", "fp_hub_dependence", "fp_all_market_makers")
             if case.get(k)]
    if case["core_pass"] and not legit and case["n_supporting"] >= 1:
        return "flagged", "all core tests pass; supporting: " + ", ".join(
            k[4:] for k in case if k.startswith("ind_") and case[k])
    if case["core_pass"] and legit:
        return "monitor", "core tests pass but legitimate explanation fits: " + ", ".join(legit)
    if case["core_pass"]:
        return "monitor", "core tests pass but no supporting indicator"
    failed = [k[2:] for k in ("t_significant", "t_against_chance", "t_dependence", "t_flat", "t_flat_vs_market")
              if not case.get(k, True)]
    if legit:
        return "cleared", "explained: " + ", ".join(legit) + "; failed: " + ", ".join(failed)
    # significant and dependent but not flat -> could be partial wash or directional flow
    if case["t_significant"] and case["t_against_chance"] and case.get("net_max", 1) <= 3 * cfg.max_net:
        return "monitor", "failed: " + ", ".join(failed)
    return "cleared", "failed: " + ", ".join(failed)


# --------------------------------------------------------------------------- controls
def control_groups(acc: pd.DataFrame, universe: pd.Index, ref_sizes: list[int], ref_vols: list[float],
                   is_mm: pd.Series, cfg: Config) -> list[tuple[str, list[int]]]:
    """Largest market makers (paired with their top partners) and random volume-matched groups."""
    rng = np.random.default_rng(cfg.seed + 1)
    out = []
    mms = acc[is_mm].sort_values("qty", ascending=False).index[: cfg.n_control_mm]
    out += [("control_mm", [int(m)]) for m in mms]          # partners filled in by caller
    u = acc.loc[universe]
    u = u[u.trades >= cfg.min_account_trades]
    if len(u) == 0:
        return out
    dec = pd.qcut(u.qty.rank(method="first"), min(10, len(u)), labels=False)
    for i in range(cfg.n_control_groups):
        k = ref_sizes[i % len(ref_sizes)] if ref_sizes else 3
        if k > len(u):
            continue                                  # no size-matched control can be formed on this tape
        v = ref_vols[i % len(ref_vols)] if ref_vols else float(u.qty.median())
        d = int(dec.iloc[np.argmin(np.abs(u.qty.to_numpy() - v))])
        pool = dec.index[dec == d].to_numpy()
        if len(pool) < k:
            # decile too small for the group size: use the k accounts closest in volume instead
            pool = u.index[np.argsort(np.abs(u.qty.to_numpy() - v), kind="stable")[:k]].to_numpy()
        out.append(("control_random", sorted(int(x) for x in rng.choice(pool, size=k, replace=False))))
    return out
