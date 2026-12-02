"""Stage 2: trader tiers, the ranking that answers task 4 ("a ranking system
showing a likelihood of each trader exhibiting an insider behavior").
The rules were fixed on 2026-10-29, before the first tier run, including the
build notes; this module applies
them and does not choose any threshold.

Unit: wallet. Each of a wallet's books (wallet x event) is passed through the
gates in order, and the first match gives that book a tier:

  1. Explained  public-data event; or a sourced public clock (tier <= 2) before
                its first paying buy; or pre_share < 0.5
  2. Low        liquidity provider (market-maker tag or a MAKER_REBATE row);
                or pre_cost < $5,000 and fewer than 3 issuer books
  3. High       pre_share >= 0.9, pre_cost >= $25,000, issuer-decided,
                lead >= 24 h, won
  4. Medium     pre_share >= 0.5, issuer-decided, won, and pre_cost >= $5,000
                or at least 3 issuer books
  5. Low        everything else

The wallet takes the highest tier any book reaches (High > Medium > Low >
Explained); that book is its best book. Within a tier, wallets are ordered by
the best book's pre_cost: dollars bought in the eventual winner before the
market moved.

Books considered: every (wallet, event) with an anticipation row ($1,000+ of
paying cost before the market clock) or with cost at or above the $5,000
floor. A book with no anticipation row has no pre-clock cost to speak of, so
it can only be Explained or Low.

Inputs: books (end mode; optionally peak mode for wallets that sold before
resolution), data/anticipation.csv, data/placebo_events.csv,
data/public_clock.csv, data/market_clock.csv, the wallet activity files (for
MAKER_REBATE rows; profiled wallets only), and ranked{suffix}.csv for the
stage-1 rank shown beside each wallet.

Options added 2026-10-30 for the final rebuild. Each defaults to the rule as
first built, so a run without them reproduces the provisional tables; each is
also reported as a sensitivity row (added after the first run):
  pre_cost_def  "gross" (as built), "net" (paying shares still held at the
                clock, at cost: changed after the first run), "loo" (the clock
                recomputed without the wallet's own transactions when it was a
                party to the clock fill), "loo_net" (both). Needs the
                2026-10-30 anticipation file; the universe is the union of the
                rows of every definition, so rows compare like for like.
  peak_won      "position" (as built: the peak position valued at the
                outcome) or "actual" (actual trading profit >= 0, which is
                what the plan of 2026-10-29 says: "realized payoff includes sale
                proceeds"). Applies only to books whose win comes from the
                peak pass (build note 6).
  rebate_cover  "profiled" (as first run: activity of the 516 profiled
                wallets) or "full" (plus data/rebate_check.csv from
                collect_rebates.py). The rule itself is unchanged.
  upside_gate   added after the first run.
  p2p_team      the P2P sale event as decided by the team (a sensitivity row).
Out-of-scope events (final label set) and events outside population.csv are
dropped before any gate.

Usage: python pipeline/tiers.py [books.parquet] [suffix] [peak_books.parquet] [anticipation.csv]
Writes data/traders_ranked{suffix}.csv and data/tiers_sensitivity{suffix}.csv.
"""
import sys
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

import config as C
from controls import load_out_of_scope, load_placebo, tag_market_makers
from population import decider_class, event_decider
from signals import load_books

COST_FLOOR = 5_000.0
RULES = {"stake_high": 25_000.0, "share_high": 0.9, "lead_high": 24.0,
         "stake_med": 5_000.0, "share_med": 0.5, "share_explained": 0.5, "repeat_n": 3,
         "share_repeat": 0.9,  # n_issuer_books counts issuer books with pre_share >= 0.9 that won
         "rebate_lp": True,  # a MAKER_REBATE row alone marks a liquidity provider
         # 2026-10-30 options, at their as-built values (see the docstring)
         "pre_cost_def": "gross", "peak_won": "position", "rebate_cover": "profiled",
         "upside_gate": False, "p2p_team": False}
SENSITIVITY = {
    "base": {},
    "High stake $10k": {"stake_high": 10_000.0},
    "High stake $50k": {"stake_high": 50_000.0},
    "High pre_share 0.8": {"share_high": 0.8},
    "High lead 6 h": {"lead_high": 6.0},
    # added after the first run (2026-10-29), not pre-registered: the rebate test
    # covers only profiled wallets and a handful of rebate rows demoted large books
    "LP by market-maker tag only (added after first run)": {"rebate_lp": False},
    # added after the first run: High needs pre-clock upside (shares minus cost) of at
    # least the High stake, Medium at least the Medium stake, so consensus NO bought
    # at 95+ cents no longer passes as an informed bet
    "upside gate (added after first run)": {"upside_gate": True},
}
# rows added 2026-10-30; each switches one option against the primary. A row
# whose option already equals the primary is skipped
OPTION_ROWS = {
    "early buying net of early sales (added after first run)": {"pre_cost_def": "net"},
    "early buying counted gross (as first built)": {"pre_cost_def": "gross"},
    # the clock row keeps the primary's gross or net counting (main() picks loo or loo_net)
    "own trades left out of the clock (added after first run)": {"pre_cost_def": "loo"},
    "peak win = actual profit (pre-registration wording)": {"peak_won": "actual"},
    "peak win = peak position at the outcome (as first built)": {"peak_won": "position"},
    "rebate test, every candidate checked, any date (as written)": {"rebate_cover": "full"},
    "rebate test, every candidate checked, rebates inside the window (added after first run)": {"rebate_cover": "full_window"},
    "rebate test on profiled wallets only (as first run)": {"rebate_cover": "profiled"},
    "no upside gate (as pre-registered)": {"upside_gate": False},
    "P2P sale event as team-decided": {"p2p_team": True},
    "P2P sale event as control (pre-registered move)": {"p2p_team": False},
    # added 2026-11-07: the one row that reverts all three changes made after the first run
    # together (no upside gate, early buying gross, rebate test as written), so the
    # rules as pre-registered are shown as one combined variant. The skip test below
    # reads the first key, so upside_gate stays first. peak_won keeps the primary's
    # "actual", which is the pre-registration's own wording.
    "rules as pre-registered (all three amendments reverted)":
        {"upside_gate": False, "pre_cost_def": "gross", "rebate_cover": "full"},
}
ORDER = {"High": 0, "Medium": 1, "Low": 2, "Explained": 3}
DEFS = ("gross", "net", "loo", "loo_net")
ALLOWED = {"pre_cost_def": set(DEFS), "peak_won": {"position", "actual"},
           "rebate_cover": {"profiled", "full", "full_window"}, "upside_gate": {True, False},
           "p2p_team": {True, False}, "rebate_lp": {True, False}}
P2P_EVENT = "270550"
CASES = {  # labeled wallets reported wherever they land (the plan of 2026-10-29)
    "google (design case)": "0xee50a31c3f5a7c77824b12a941a54388a2827ed6",
    "axiom (held out)": "0x1d9af60c679cd0b577c3c4ccb4b1a4be4174426d",
    "p2p team (held out)": "0xda2931cff103294e80e29e531f91ef2911d328e9",
    "beast games (held out)": "0xa1f3cf8ba7410956a2955d5300a9be7ff1dbc07e",
    "halftime (held out)": "0x40d9ac81a425f14d2c490c41ac8969c0cbcfd472",  # once its events are in
    "google 03:04 sweeper (negative)": "0x6b592c31f9a267ffeea69b889ab4b212320ad12a",
}


def public_clock(max_tier=2):
    """event_id -> epoch seconds, for rows with a time and source_tier <= max_tier."""
    p = C.DATA / "public_clock.csv"
    df = pd.read_csv(p, dtype=str)
    df = df[df["event_id"].fillna("").str.strip().ne("") & df["first_public_utc"].fillna("").str.strip().ne("")]
    df = df[pd.to_numeric(df["source_tier"], errors="coerce") <= max_tier]
    return {e.strip(): pd.Timestamp(t).timestamp() for e, t in zip(df["event_id"], df["first_public_utc"])}


def clocked_events(path=None, placebo=None):
    """Events with at least one surprise clock (winner traded below 0.5, then
    re-priced). Placebo status comes from the current list when one is given,
    else from the column the clock file was built with."""
    mc = pd.read_csv(path or C.DATA / "market_clock.csv", dtype={"event_id": str})
    pl = mc["event_id"].isin(placebo) if placebo is not None else mc["placebo"].astype(bool)
    return set(mc.loc[(mc["jump_size"] >= 0.5) & ~pl, "event_id"])


def maker_rebates(cover="profiled"):
    """proxy_wallet -> (MAKER_REBATE rows, USDC), from data/maker_rebates.parquet
    (rebate_rows.py consolidates the raw rows into it).
    profiled     the activity files of the profiled wallets (as first run)
    full         plus the rows collect_rebates.py pulled for every other
                 candidate, any date
    full_window  the same rows, counting only rebates paid inside the window"""
    cols = ["proxy_wallet", "type", "timestamp", "usdc_size"]
    src = C.CANON / "maker_rebates.parquet"
    if not src.exists():
        raise SystemExit(f"{src} not found; build it with rebate_rows.py")
    rows = pd.read_parquet(src)
    if cover == "profiled":
        rows = rows[rows["source"] == "activity"]
    else:
        chk = C.CANON / "rebate_check.csv"
        if not chk.exists():
            raise SystemExit(f"rebate_cover={cover} needs {chk} (collect_rebates.py)")
        x = pd.read_csv(chk)
        if (x["status"] != "ok").any():
            print(f"warning: {int((x['status'] != 'ok').sum())} wallets failed in rebate_check.csv and count as "
                  f"unchecked", file=sys.stderr)
    r = rows[cols].reset_index(drop=True)
    r["proxy_wallet"] = r["proxy_wallet"].str.lower()
    r["timestamp"] = pd.to_numeric(r["timestamp"])
    r["usdc_size"] = pd.to_numeric(r["usdc_size"], errors="coerce")
    r = r.drop_duplicates()  # a profiled wallet's rows can also be in the pulled set
    if cover == "full_window":
        w0, w1 = pd.Timestamp(C.WINDOW_START).timestamp(), pd.Timestamp(C.WINDOW_END).timestamp()
        r = r[(r["timestamp"] >= w0) & (r["timestamp"] < w1)]
    g = r.groupby("proxy_wallet")["usdc_size"].agg(["size", "sum"])
    return g.rename(columns={"size": "rebate_rows", "sum": "rebate_usd"})


def anticipation(defn="gross", path=None, placebo=None):
    """One row per (wallet, event) for one pre-cost definition: units summed,
    lead cost-weighted. Three descriptive columns, not used by the
    pre-registered gates: pre_vwap (average price paid before the clock),
    pre_upside (what those buys stood to gain: shares minus cost) and
    event_pre_wallets (how many wallets bought $1,000+ of the eventual winner
    before the clock in the same event: the crowd). Paying tokens include the
    NO of every loser in a negative-risk event, so a near-certain NO bought at
    97 cents counts as pre-clock cost like a long shot.
    defn: gross (as built), net, loo, loo_net; see the module docstring."""
    a = pd.read_csv(path or C.DATA / "anticipation.csv", dtype={"event_id": str})
    if placebo is not None:
        a = a[~a["event_id"].isin(placebo)]
    loo = defn.startswith("loo")
    sfx = "_loo" if loo else ""
    need = ("paying_cost_pre_net" if defn.endswith("net") else "paying_cost_pre") + sfx
    if defn != "gross" and need not in a.columns:
        raise SystemExit(f"anticipation file has no {need} column for pre_cost_def={defn}; "
                         "build it with the 2026-10-30 anticipation.py")
    if "std_row" in a.columns and not loo:
        a = a[a["std_row"].astype(bool)]
    if defn.endswith("net"):
        cost, sh = a[f"paying_cost_pre_net{sfx}"], a[f"pre_shares_net{sfx}"]
    else:
        cost = a[f"paying_cost_pre{sfx}"]
        sh = cost / a[f"pre_vwap{sfx}"]
    a = a.assign(_cost=cost, _sh=sh, _post=a[f"paying_cost_post{sfx}"], _lead=a[f"lead_hours{sfx}"],
                 _first=a[f"first_pre_utc{sfx}"])
    flag = {"net": "net_row", "loo": "loo_row", "loo_net": "loo_net_row"}.get(defn)
    if flag and flag in a.columns:  # the $1,000 floor on unrounded values (anticipation.py)
        a = a[a[flag].astype(bool)]
    elif flag:
        a = a[a["_cost"].fillna(0.0) >= 1000.0]
    a["lead_w"] = a["_lead"] * a["_cost"]
    a["first_pre_ts"] = pd.to_datetime(a["_first"]).map(lambda t: t.timestamp())
    g = a.groupby(["proxy_wallet", "event_id"]).agg(
        pre_cost=("_cost", "sum"), post_cost=("_post", "sum"),
        lead_w=("lead_w", "sum"), sh=("_sh", "sum"), first_pre_ts=("first_pre_ts", "min")).reset_index()
    g["pre_share"] = g["pre_cost"] / (g["pre_cost"] + g["post_cost"])
    g["lead_hours"] = g["lead_w"] / g["pre_cost"]
    g["pre_vwap"] = g["pre_cost"] / g["sh"]
    g["pre_upside"] = g["sh"] - g["pre_cost"]
    g["event_pre_wallets"] = g.groupby("event_id")["proxy_wallet"].transform("nunique")
    return g.drop(columns=["lead_w", "sh"])


ANT_COLS = ["pre_cost", "post_cost", "pre_share", "lead_hours", "pre_vwap", "pre_upside", "first_pre_ts",
            "event_pre_wallets"]


def book_table(books_path, peak_path=None, ant_path=None, defs=("gross",), placebo=None, events=None):
    """events: if given, the in-scope event ids (population.csv minus
    out-of-scope); books of other events are dropped first."""
    cols = ["proxy_wallet", "event_id", "event_title", "cost_usd", "first_ts", "maker_share", "two_sided_share"]
    books = load_books(books_path)
    books["event_id"] = books["event_id"].astype(str)
    if events is not None:
        books = books[books["event_id"].isin(events)]
    wcol = "won_payoff" if "won_payoff" in books else "won_best"
    mm_tags, _ = tag_market_makers(books)
    b = books[cols + [wcol]].rename(columns={wcol: "won"})
    # placebo-event rows are kept: gate 1 explains those books whatever their figures,
    # and the control side of heuristics.csv needs them (review, 2026-10-30)
    ants = {d: anticipation(d, ant_path) for d in defs}
    if events is not None:
        ants = {d: g[g["event_id"].isin(events)] for d, g in ants.items()}
    keys = pd.concat([g[["proxy_wallet", "event_id"]] for g in ants.values()]).drop_duplicates()
    keep = b["cost_usd"] >= COST_FLOOR
    keep |= b.set_index(["proxy_wallet", "event_id"]).index.isin(keys.set_index(["proxy_wallet", "event_id"]).index)
    t = b[keep].merge(keys, on=["proxy_wallet", "event_id"], how="outer")
    for d, g in ants.items():
        t = t.merge(g.rename(columns={c: f"{c}__{d}" for c in ANT_COLS}), on=["proxy_wallet", "event_id"], how="left")
    t["won_source"] = t["won"].notna().map({True: "end", False: ""})
    t["won_peak_actual"] = pd.NA
    has_pnl = False
    if peak_path is not None and Path(peak_path).exists():
        pcols = ["proxy_wallet", "event_id", "won_payoff", "event_title", "first_ts"]
        has_pnl = "trading_pnl_usd" in pq.read_schema(peak_path).names
        pk = pd.read_parquet(peak_path, columns=pcols + (["trading_pnl_usd"] if has_pnl else []))
        if not has_pnl:
            pk["trading_pnl_usd"] = float("nan")
        pk["event_id"] = pk["event_id"].astype(str)
        pk = pk.rename(columns={"won_payoff": "won_peak", "event_title": "title_peak", "first_ts": "first_ts_peak"})
        t = t.merge(pk, on=["proxy_wallet", "event_id"], how="left")
        fill = t["won"].isna() & t["won_peak"].notna()
        # actual trading profit >= 0 (the plan of 2026-10-29); the tolerance absorbs float noise only
        t["won_peak_actual"] = (t["trading_pnl_usd"] >= -1e-6).where(fill & t["trading_pnl_usd"].notna())
        t.loc[fill, "won"] = t.loc[fill, "won_peak"]
        t.loc[fill, "won_source"] = "peak"
        t["event_title"] = t["event_title"].fillna(t["title_peak"])
        t["first_ts"] = t["first_ts"].fillna(t["first_ts_peak"])
        t = t.drop(columns=["won_peak", "title_peak", "first_ts_peak", "trading_pnl_usd"])
    pop = pd.read_csv(C.POPULATION_CSV, dtype=str).drop_duplicates("event_id")[["event_id", "event_title"]]
    t = t.merge(pop.rename(columns={"event_title": "title_pop"}), on="event_id", how="left")
    t["event_title"] = t["event_title"].fillna(t["title_pop"])
    t = t.drop(columns="title_pop")
    t.attrs["peak_pnl"] = has_pnl  # set last: merges drop attrs
    return t, mm_tags


def classify(t, mm_tags, rebates, placebo, clock, clocked, rules):
    """rebates: {"profiled": frame, "full": frame} (or one frame, used for both)."""
    t = t.copy()
    d = rules["pre_cost_def"]
    for c in ANT_COLS:
        t[c] = t[f"{c}__{d}"] if f"{c}__{d}" in t.columns else pd.NA
    t["pre_cost"] = pd.to_numeric(t["pre_cost"]).fillna(0.0)
    for c in ("post_cost", "pre_share", "lead_hours", "pre_vwap", "pre_upside", "first_pre_ts", "event_pre_wallets"):
        t[c] = pd.to_numeric(t[c])
    if rules["peak_won"] == "actual":
        pk = t["won_source"] == "peak"
        if pk.any() and not t.attrs.get("peak_pnl", False):
            raise SystemExit("peak_won=actual needs trading_pnl_usd in the peak books")
        t.loc[pk, "won"] = t.loc[pk, "won_peak_actual"]
    t["decider"] = event_decider(t["event_title"])
    t["decider_class"] = t["decider"].map(decider_class)
    t.loc[t["event_id"].isin(placebo), "decider_class"] = "public-data"
    p2p = t["event_id"] == P2P_EVENT
    if rules["p2p_team"]:
        t.loc[p2p, "decider"] = "Protocol team (own sale)"
        t.loc[p2p, "decider_class"] = "issuer-decided"
    elif C.LABEL_SET == "final":  # the pre-registered move: sale commitments are public data
        t.loc[p2p, "decider"] = "Public data: sale commitments"
        t.loc[p2p, "decider_class"] = "public-data"
    first_buy = t["first_pre_ts"].fillna(t["first_ts"])
    pc = t["event_id"].map(clock)
    t["after_public_clock"] = pc.notna() & (first_buy >= pc)
    t["mm_tag"] = t["proxy_wallet"].map(mm_tags).eq(True)
    rb = rebates[rules["rebate_cover"]] if isinstance(rebates, dict) else rebates
    t["rebate_rows"] = t["proxy_wallet"].str.lower().map(rb["rebate_rows"]).fillna(0).astype(int)
    t["liquidity_provider"] = t["mm_tag"] | ((t["rebate_rows"] > 0) & rules["rebate_lp"])
    won = t["won"].astype("boolean")
    issuer = t["decider_class"] == "issuer-decided"
    rep = issuer & (t["pre_share"] >= rules["share_repeat"]) & won.fillna(False)
    t["n_issuer_books"] = rep.groupby(t["proxy_wallet"]).transform("sum").astype(int)
    t["has_clock"] = t["event_id"].isin(clocked)

    tier = pd.Series("Low", index=t.index)
    gate = pd.Series("5 low: none of the above", index=t.index)
    done = pd.Series(False, index=t.index)

    def assign(mask, name, why):
        m = mask & ~done
        tier[m] = name
        gate[m] = why
        done[m] = True

    assign(t["decider_class"] == "public-data", "Explained", "1 explained: public-data event")
    assign(t["after_public_clock"], "Explained", "1 explained: bought after the news was public")
    assign(t["pre_share"] < rules["share_explained"], "Explained", "1 explained: most money followed the market")
    assign(t["liquidity_provider"], "Low", "2 low: liquidity provider")
    assign((t["pre_cost"] < rules["stake_med"]) & (t["n_issuer_books"] < rules["repeat_n"]), "Low", "2 low: small stake")
    high = ((t["pre_share"] >= rules["share_high"]) & (t["pre_cost"] >= rules["stake_high"]) & issuer
            & (t["lead_hours"] >= rules["lead_high"]) & won.fillna(False))
    med = ((t["pre_share"] >= rules["share_med"]) & issuer & won.fillna(False)
           & ((t["pre_cost"] >= rules["stake_med"]) | (t["n_issuer_books"] >= rules["repeat_n"])))
    if rules.get("upside_gate"):  # sensitivity row added after the first run; see SENSITIVITY
        high &= t["pre_upside"] >= rules["stake_high"]
        med &= (t["pre_upside"] >= rules["stake_med"]) | (t["n_issuer_books"] >= rules["repeat_n"])
    assign(high, "High", "3 high")
    assign(med, "Medium", "4 medium")
    t["tier"] = tier
    t["gate"] = gate
    return t


def why_not(r):
    """For a book that fell to gate 5: which High/Medium conditions it missed."""
    miss = []
    if r["decider_class"] != "issuer-decided":
        miss.append(f"{r['decider_class']} event")
    if pd.isna(r["won"]):
        miss.append("outcome of the book unknown")
    elif not bool(r["won"]):
        miss.append("did not cover its cost")
    if pd.isna(r["pre_share"]):
        miss.append("no pre-clock buying recorded" if r["has_clock"] else "no surprise to anticipate")
    return "; ".join(miss) or "missed High on stake, share or lead"


def reason(r):
    lead = f"{r['lead_hours']:,.0f} h" if pd.notna(r["lead_hours"]) else "n/a"
    share = f"{r['pre_share']:.0%}" if pd.notna(r["pre_share"]) else "n/a"
    base = f"${r['pre_cost']:,.0f} bought before the market moved ({share} of its paying cost, lead {lead})"
    where = f"in {r['decider']} ({r['decider_class']})"
    if r["tier"] in ("High", "Medium"):
        rep = f"; {r['n_issuer_books']} issuer books like it" if r["n_issuer_books"] >= RULES["repeat_n"] else ""
        return f"{base} {where}; the book covered its cost{rep}."
    if r["gate"].startswith("1"):
        return f"{r['gate'][13:].capitalize()}: {str(r['event_title'])[:60]} ({r['decider']})."
    if r["gate"] == "2 low: liquidity provider":
        src = "market-maker tag" if r["mm_tag"] else f"{r['rebate_rows']} maker-rebate rows"
        return f"Liquidity provider ({src}); {base} {where}."
    if r["gate"] == "2 low: small stake":
        return f"Stake under $5,000 before the move; {base} {where}."
    return f"{base} {where}; {why_not(r)}."


def wallets(t):
    t = t.assign(_o=t["tier"].map(ORDER)).sort_values(["proxy_wallet", "_o", "pre_cost"], ascending=[True, True, False])
    agg = t.groupby("proxy_wallet").agg(n_books=("event_id", "size"), wallet_pre_cost=("pre_cost", "sum"))
    best = t.groupby("proxy_wallet").head(1).set_index("proxy_wallet")
    w = best.join(agg).reset_index()
    w["reason"] = w.apply(reason, axis=1)
    w = w.sort_values(["_o", "pre_cost", "cost_usd"], ascending=[True, False, False]).reset_index(drop=True)
    w["rank"] = range(1, len(w) + 1)
    w["tier_rank"] = w.groupby("tier").cumcount() + 1
    return w


def main(books_path=None, suffix="", peak_path=None, ant_path=None, primary=None, clock_path=None):
    """primary: option overrides that make the primary rules (the final run
    passes the decisions file here); the sensitivity rows apply on top of it."""
    primary = dict(primary or {})
    for k, v in primary.items():
        if k not in RULES:
            raise SystemExit(f"unknown primary option {k!r}")
        if k in ALLOWED and v not in ALLOWED[k]:
            raise SystemExit(f"primary {k}={v!r} not in {sorted(map(str, ALLOWED[k]))}")
    books_path = books_path or C.BOOKS / "books.parquet"
    ant = pd.read_csv(ant_path or C.DATA / "anticipation.csv", nrows=1)
    defs = DEFS if "paying_cost_pre_loo" in ant.columns else ("gross",)
    if primary.get("pre_cost_def", "gross") not in defs:
        raise SystemExit(f"pre_cost_def={primary['pre_cost_def']} needs the 2026-10-30 anticipation file")
    placebo = load_placebo()
    pop_events = set(pd.read_csv(C.POPULATION_CSV, dtype=str)["event_id"]) - load_out_of_scope()
    t, mm_tags = book_table(books_path, peak_path, ant_path, defs, placebo, pop_events)
    covers = {"profiled", primary.get("rebate_cover", "profiled")}
    if (C.CANON / "rebate_check.csv").exists():
        covers |= {"full", "full_window"}
    rebates = {c: maker_rebates(c) for c in covers}
    clock, clocked = public_clock(), clocked_events(clock_path, placebo)
    print(f"books considered {len(t):,}; wallets {t['proxy_wallet'].nunique():,}; pre-cost definitions {defs}; "
          f"rebate wallets by coverage {dict((c, len(r)) for c, r in rebates.items())}; "
          f"public clocks (tier <= 2) {len(clock)}; clocked events {len(clocked)}", file=sys.stderr)

    ranked_path = C.DATA / f"ranked{suffix}.csv"
    s1 = (pd.read_csv(ranked_path, usecols=["proxy_wallet", "rank"]).groupby("proxy_wallet")["rank"].min()
          if ranked_path.exists() else pd.Series(dtype=float))

    base_rules = {**RULES, **primary}
    rows = dict(SENSITIVITY)
    if not base_rules["rebate_lp"]:
        # tag-only primary: that row would repeat the base, and the rebate rows
        # below switch the rebate test back on at each coverage instead
        rows.pop("LP by market-maker tag only (added after first run)", None)
    for name, over in OPTION_ROWS.items():
        k, v = next(iter(over.items()))
        if k == "pre_cost_def" and v == "loo" and str(base_rules["pre_cost_def"]).endswith("net"):
            v, over = "loo_net", {"pre_cost_def": "loo_net"}
        if k == "rebate_cover":
            if v not in rebates:
                continue
            if not base_rules["rebate_lp"]:
                rows[name] = {"rebate_cover": v, "rebate_lp": True}
                continue
        if base_rules.get(k) != v and (k != "pre_cost_def" or v in defs):
            rows[name] = over
    if base_rules["upside_gate"]:
        rows.pop("upside gate (added after first run)", None)
    else:
        rows.pop("no upside gate (as pre-registered)", None)
    sens, out = [], None
    for name, over in rows.items():
        bk = classify(t, mm_tags, rebates, placebo, clock, clocked, {**base_rules, **over})
        w = wallets(bk)
        row = {"variant": name, **{k: int((w["tier"] == k).sum()) for k in ORDER}}
        for label, addr in CASES.items():
            m = w[w["proxy_wallet"] == addr]
            row[label] = f"{m['tier'].iloc[0]} #{int(m['tier_rank'].iloc[0])}" if len(m) else "not considered"
        sens.append(row)
        if name == "base":
            out = w
            # every book with the gate it reached, for heuristics.py and as an artifact
            bk[["proxy_wallet", "event_id", "event_title", "decider", "decider_class", "tier", "gate", "pre_cost",
                "post_cost", "pre_share", "lead_hours", "pre_vwap", "pre_upside", "event_pre_wallets", "won",
                "won_source", "after_public_clock", "liquidity_provider", "mm_tag", "rebate_rows",
                "n_issuer_books", "cost_usd"]].to_csv(C.DATA / f"tier_books{suffix}.csv", index=False)
    out["stage1_best_rank"] = out["proxy_wallet"].map(s1)
    cols = ["rank", "tier", "tier_rank", "proxy_wallet", "reason", "gate", "event_id", "event_title", "decider",
            "decider_class", "pre_cost", "post_cost", "pre_share", "lead_hours", "pre_vwap", "pre_upside", "event_pre_wallets",
            "won", "won_source",
            "after_public_clock", "liquidity_provider", "mm_tag", "rebate_rows", "n_issuer_books", "n_books",
            "wallet_pre_cost", "cost_usd", "stage1_best_rank"]
    out = out[cols].rename(columns={"event_id": "best_event_id", "event_title": "best_event_title",
                                    "cost_usd": "best_book_cost_usd"})
    out.to_csv(C.DATA / f"traders_ranked{suffix}.csv", index=False)
    sens = pd.DataFrame(sens)
    sens.to_csv(C.DATA / f"tiers_sensitivity{suffix}.csv", index=False)
    print(sens.to_string(index=False), file=sys.stderr)
    return out, sens


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0] if len(a) > 0 else None, a[1] if len(a) > 1 else "", a[2] if len(a) > 2 else None,
         a[3] if len(a) > 3 else None)
