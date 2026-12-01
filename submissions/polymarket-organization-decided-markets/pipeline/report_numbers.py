"""Named numbers for the report: every figure the prose quotes as {{key}} comes
from here, and check.py renders REPORT.md from REPORT.src.md with them.

Reads the run folder (config.DATA): population.csv, window_excluded_events.csv,
placebo_events.csv, out_of_scope_events.csv, ranked{,_peak,_clip}.csv,
report_numbers{,_peak,_clip}.json (written by run_phase1.py),
traders_ranked.csv, tiers_sensitivity.csv, heuristics.csv,
evaluation_placebo.csv; the shared tape manifest. Adds flat, dotted keys to
report_numbers.json (existing keys are kept), formatted for prose: integers
with thousands separators, shares as percentages, probabilities to two
places. The full key list with values is written to report_numbers_keys.csv.

Usage: python report_numbers.py (run inside the final run's environment;
final_rebuild.py does).
"""
import json
import re
import sys

import numpy as np
import pandas as pd

import config as C

CASES = {  # wallet, event used for the stage-1 rows
    "google": ("0xee50a31c3f5a7c77824b12a941a54388a2827ed6", "59297"),
    "axiom": ("0x1d9af60c679cd0b577c3c4ccb4b1a4be4174426d", "225752"),
    "beast": ("0xa1f3cf8ba7410956a2955d5300a9be7ff1dbc07e", "151910"),
    "p2p": ("0xda2931cff103294e80e29e531f91ef2911d328e9", "270550"),
    "halftime": ("0x40d9ac81a425f14d2c490c41ac8969c0cbcfd472", "28829"),
}
TIER_CASES = {"google": "google (design case)", "axiom": "axiom (held out)", "p2p": "p2p team (held out)",
              "beast": "beast games (held out)", "halftime": "halftime (held out)",
              "sweeper": "google 03:04 sweeper (negative)"}


def n(v):
    return f"{int(round(v)):,}"


def pct(v, places=1):
    return f"{100 * v:.{places}f}%"


def pb_upper(ps, k):
    d = np.zeros(len(ps) + 1)
    d[0] = 1.0
    for p in ps:
        d[1:] = d[1:] * (1 - p) + d[:-1] * p
        d[0] *= 1 - p
    return float(d[k:].sum())


def slug(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:48]


def stage1(out, mode, suffix):
    f = C.DATA / f"ranked{suffix}.csv"
    if not f.exists():
        return
    r = pd.read_csv(f, dtype={"event_id": str}).sort_values("rank")
    out[f"{mode}.ranked_books"] = n(len(r))
    out[f"{mode}.ranked_wallets"] = n(r["proxy_wallet"].nunique())
    for k in (20, 100, 500):
        top = r.head(k)
        res = top[top["won_payoff"].notna()]
        won = res["won_payoff"].astype(str).str.lower().eq("true")
        ps = res["p_breakeven"].clip(0, 1).to_numpy()
        out[f"{mode}.top{k}.covered"] = n(won.sum())
        out[f"{mode}.top{k}.expected"] = f"{ps.sum():.1f}"
        out[f"{mode}.top{k}.p_at_least"] = f"{pb_upper(ps, int(won.sum())):.2f}"
        out[f"{mode}.top{k}.wallets"] = n(top["proxy_wallet"].nunique())
    allw = r["won_payoff"].astype(str).str.lower().eq("true")
    out[f"{mode}.all.covered"] = n(allw.sum())
    out[f"{mode}.all.expected"] = f"{r['p_breakeven'].clip(0, 1).sum():.1f}"
    zero = r[r["score"] == 0]  # one tie: their order is by wallet and means nothing
    out[f"{mode}.score_zero.books"] = n(len(zero))
    out[f"{mode}.score_zero.first_rank"] = n(zero["rank"].min()) if len(zero) else "none"
    for name, (w, e) in CASES.items():
        b = r[(r["proxy_wallet"] == w) & (r["event_id"] == e)]
        out[f"case.{name}.{mode}.rank"] = n(b["rank"].iloc[0]) if len(b) else "not ranked"
        if len(b):
            out[f"case.{name}.{mode}.event_rank"] = n(b["event_rank"].iloc[0])
            out[f"case.{name}.{mode}.event_books"] = n(b["event_books"].iloc[0])
            out[f"case.{name}.{mode}.tied_books"] = n((r["score"] == b["score"].iloc[0]).sum())
        bb = r[r["proxy_wallet"] == w]
        out[f"case.{name}.{mode}.best_rank"] = n(bb["rank"].min()) if len(bb) else "not ranked"
    js = C.DATA / f"report_numbers{suffix}.json"
    if js.exists():
        j = json.loads(js.read_text(encoding="utf-8"))
        for k, v in (j.get("excluded") or {}).items():
            out[f"{mode}.excluded.{k}"] = n(v)
        out[f"{mode}.books_all"] = n(j.get("books", 0))
        out[f"{mode}.market_makers_tagged"] = n(j.get("market_makers_tagged", 0))


def main():
    out = {}
    path = C.DATA / "report_numbers.json"
    base = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    pop = pd.read_csv(C.POPULATION_CSV, dtype=str)
    out["events.in_window"] = n(pop["event_id"].nunique())
    out["markets.in_window"] = n(len(pop))
    ex = C.DATA / "window_excluded_events.csv"
    if ex.exists():
        x = pd.read_csv(ex, dtype=str)
        out["events.swept"] = n(pop["event_id"].nunique() + len(x))
        out["events.window_excluded"] = n(len(x))
        out["events.window_excluded.before"] = n((x["reason"] == "closed before the window opened").sum())
        out["events.window_excluded.after"] = n((x["reason"] == "closed after the window ended").sum())
    man = pd.read_csv(C.MANIFEST, dtype={"condition_id": str})
    man = man[man["condition_id"].isin(set(pop["condition_id"]))]
    out["tapes.markets"] = n(len(man))
    out["tapes.fills"] = n(pd.to_numeric(man["rows"]).sum())
    out["tapes.taker_fills"] = n(pd.to_numeric(man["taker_rows"]).sum())
    out["tapes.maker_share"] = pct(1 - pd.to_numeric(man["taker_rows"]).sum() / pd.to_numeric(man["rows"]).sum(), 0)
    pl = pd.read_csv(C.DATA / "placebo_events.csv", dtype=str)
    oos_f = C.DATA / "out_of_scope_events.csv"
    oos = pd.read_csv(oos_f, dtype=str) if oos_f.exists() else pd.DataFrame(columns=["event_id"])
    out["events.control"] = n(len(pl))
    out["events.out_of_scope"] = n(len(oos))
    out["events.searched"] = n(pop["event_id"].nunique() - len(pl) - len(oos))
    for mode, suffix in (("end", ""), ("peak", "_peak"), ("clip", "_clip")):
        stage1(out, mode, suffix)
    tr = C.DATA / "traders_ranked.csv"
    if tr.exists():
        t = pd.read_csv(tr)
        for k in ("High", "Medium", "Low", "Explained"):
            out[f"tiers.{k.lower()}"] = n((t["tier"] == k).sum())
        out["tiers.wallets"] = n(len(t))
        for name, addr in {"google": CASES["google"][0], "axiom": CASES["axiom"][0], "p2p": CASES["p2p"][0],
                           "beast": CASES["beast"][0], "halftime": CASES["halftime"][0],
                           "sweeper": "0x6b592c31f9a267ffeea69b889ab4b212320ad12a"}.items():
            m = t[t["proxy_wallet"] == addr]
            out[f"tiers.case.{name}"] = f"{m['tier'].iloc[0]} #{int(m['tier_rank'].iloc[0])}" if len(m) else "not considered"
    ts = C.DATA / "tiers_sensitivity.csv"
    if ts.exists():
        s = pd.read_csv(ts)
        for _, r in s.iterrows():
            key = f"sens.{slug(r['variant'])}"
            for k in ("High", "Medium", "Low", "Explained"):
                out[f"{key}.{k.lower()}"] = n(r[k])
            for name, col in TIER_CASES.items():
                if col in s.columns:
                    out[f"{key}.case.{name}"] = str(r[col])
    hz = C.DATA / "heuristics.csv"
    if hz.exists():
        out["heuristics.count"] = n(len(pd.read_csv(hz)))
    ep = C.DATA / "evaluation_placebo.csv"
    if ep.exists():
        e = pd.read_csv(ep)
        for _, r in e.iterrows():
            out[f"placebo.{r['mode']}.top{int(r['top_k'])}.observed"] = n(r["placebo_books_observed"])
            out[f"placebo.{r['mode']}.top{int(r['top_k'])}.expected"] = f"{r['expected_at_base_rate']:.1f}"
    base.update(out)
    path.write_text(json.dumps(base, indent=1), encoding="utf-8", newline="\n")
    pd.DataFrame(sorted(out.items()), columns=["key", "value"]).to_csv(C.DATA / "report_numbers_keys.csv", index=False)
    print(f"{len(out)} report numbers -> {path} (keys listed in report_numbers_keys.csv)", file=sys.stderr)


if __name__ == "__main__":
    main()
