"""Define the study population: event markets in the window decided by an
identifiable organization's announcement or data release.

Input: the Gamma events sweep (phase0/data/events_window.jsonl; closed events,
end date inside the window, volume at or above MIN_EVENT_VOLUME).
Output: data/population.csv, one row per market, with the resolved outcome,
CLOB token ids, negative-risk flag and a 'decider' label.

Rules are in config.py so they can be read in one place.
"""
import json
import re
import sys
import time
from pathlib import Path

import pandas as pd
import requests

import config as C


def load_events(path=None):
    rows = []
    with C.open_text(path or C.RAW_EVENTS) as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def in_population(event):
    tags = {t.lower() for t in event.get("tags", [])}
    if tags & C.EXCLUDE_TAGS and not re.search(C.TAG_EXCEPTION_TITLE, event.get("title", ""), re.I):
        return False
    if re.search(C.EXCLUDE_TITLE, event.get("title", ""), re.I):
        return False
    return True


def decider(title):
    if C.LABEL_SET == "final":
        return decider_final(title)
    for name, pat in C.DECIDERS:
        if re.search(pat, title, re.I):
            return name
    return "unclassified"


def decider_final(title):
    """The final label set (config.py, written 2026-10-30): the P2P override if
    chosen, the public-data families, DECIDERS, then the draft rules with the
    seven fixes for titles DECIDERS leaves unclassified."""
    if C.P2P_TEAM_DECIDED and re.search(C.P2P_TEAM_PATTERN, title, re.I):
        return "Protocol team (own sale)"
    for name, pat in C.PUBLIC_DATA_FAMILIES:
        if re.search(pat, title, re.I):
            return name
    for name, pat in C.DECIDERS:
        if re.search(pat, title, re.I):
            return name
    for name, _, pat in C.LABEL_RULES:
        if re.search(pat, title, re.I):
            return name
    return "unclassified"


def decider_class(label):
    """issuer-decided, public-data, out-of-scope or unclassified, for a label
    from decider(). Under the provisional set every named label is
    issuer-decided and the placebo list alone marks public data."""
    if label == "unclassified":
        return "unclassified"
    if C.LABEL_SET != "final":
        return "issuer-decided"
    if label in C.FINAL_OUT_OF_SCOPE_DECIDERS:
        return "out-of-scope"
    if label in C.FINAL_PLACEBO_DECIDERS or label.startswith("Public data:"):
        return "public-data"
    rule = {name: cls for name, cls, _ in C.LABEL_RULES}.get(label)
    if rule == "placebo":
        return "public-data"
    if rule == "out_of_scope":
        return "out-of-scope"
    return "issuer-decided"


def event_decider(titles):
    """One label per event, from the event title alone, matching build_placebo.
    The per-market column (title + question) can differ inside one event: an
    AI-leaderboard event whose questions name Google was labeled 'Google'
    from its first market (corrected 2026-10-28)."""
    return titles.fillna("").map(decider)


def fetch_market(market_id, session):
    for attempt in range(4):
        try:
            r = session.get(f"{C.GAMMA}/markets/{market_id}", timeout=C.TIMEOUT)
            if r.status_code == 200:
                return r.json()
        except requests.RequestException:
            pass
        time.sleep(2 * (attempt + 1))
    return None


def main(events_path=None, out_path=None, only=None, reuse_path=None):
    """events_path: sweep file (default the Phase 0 sweep); out_path: output
    CSV (default data/population.csv); only: restrict to these event ids;
    reuse_path: an earlier population CSV whose events are copied rather than
    refetched (market metadata does not change after resolution)."""
    events = load_events(events_path)
    pop = [e for e in events if in_population(e) and (not only or e["id"] in only)]
    reuse = pd.DataFrame()
    if reuse_path and Path(reuse_path).exists():
        reuse = pd.read_csv(reuse_path, dtype=str)
        reuse = reuse[reuse["event_id"].isin({e["id"] for e in pop})]
        pop = [e for e in pop if e["id"] not in set(reuse["event_id"])]
    print(f"events in sweep {len(events)}, to fetch {len(pop)} "
          f"({sum(e['nMarkets'] for e in pop)} markets), reused {reuse['event_id'].nunique() if len(reuse) else 0}",
          file=sys.stderr)

    session = requests.Session()
    session.headers["User-Agent"] = "polymarket-insider-study"
    out = []
    for i, e in enumerate(pop, 1):
        for m in e.get("markets", []):
            g = fetch_market(m["id"], session) or {}
            time.sleep(C.SLEEP)
            outcomes = json.loads(g.get("outcomes") or m.get("outcomes") or "[]")
            prices = json.loads(g.get("outcomePrices") or m.get("prices") or "[]")
            tokens = json.loads(g.get("clobTokenIds") or "[]")
            win = next((k for k, p in enumerate(prices) if p == "1"), None)
            out.append({
                "event_id": e["id"],
                "event_slug": e.get("slug"),
                "event_title": e.get("title"),
                "event_volume": e.get("volume"),
                "event_end": e.get("endDate"),
                "neg_risk": e.get("negRisk"),
                "tags": ",".join(e.get("tags", [])),
                "decider": decider(e.get("title", "") + " " + (m.get("q") or "")),
                "market_id": m["id"],
                "question": g.get("question") or m.get("q"),
                "condition_id": g.get("conditionId") or m.get("cid"),
                "token_yes": tokens[0] if len(tokens) > 0 else None,
                "token_no": tokens[1] if len(tokens) > 1 else None,
                "outcome_0": outcomes[0] if outcomes else None,
                "outcome_1": outcomes[1] if len(outcomes) > 1 else None,
                "winner_index": win,
                "winner": outcomes[win] if win is not None and win < len(outcomes) else None,
                "market_volume": g.get("volumeNum") or m.get("vol"),
                "start_date": g.get("startDate"),
                "end_date": g.get("endDate") or m.get("end"),
                "closed_time": g.get("closedTime") or m.get("closedTime"),
                "uma_end_date": g.get("umaEndDate"),
                "uma_status": g.get("umaResolutionStatus") or m.get("umaStatus"),
                "gamma_version": g.get("version"),
                "resolution_source": g.get("resolutionSource"),
            })
        if i % 10 == 0:
            print(f"  {i}/{len(pop)} events", file=sys.stderr)

    df = pd.concat([reuse, pd.DataFrame(out).astype(str).replace({"None": None, "nan": None})], ignore_index=True)
    C.DATA.mkdir(parents=True, exist_ok=True)
    out_path = Path(out_path) if out_path else C.POPULATION_CSV
    df.to_csv(out_path, index=False)
    print(f"wrote {out_path} rows={len(df)} resolved={df['winner'].notna().sum()}",
          file=sys.stderr)
    print(df["decider"].value_counts().to_string(), file=sys.stderr)


def relabel():
    """Recompute the decider column from config.DECIDERS without refetching."""
    df = pd.read_csv(C.POPULATION_CSV, dtype=str)
    df["decider"] = (df["event_title"].fillna("") + " " + df["question"].fillna("")).map(decider)
    df.to_csv(C.POPULATION_CSV, index=False)
    print(df["decider"].value_counts().to_string(), file=sys.stderr)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--relabel":
        relabel()
    elif len(sys.argv) > 1 and sys.argv[1] == "--v2":
        # complete keyset sweep (sweep_closed.py); reuse the v1 rows
        only = set(sys.argv[2:]) or None
        out = C.DATA / ("population_v2.csv" if not only else "population_extra.csv")
        main(C.ROOT / "phase0" / "data" / "events_window_v2.jsonl", out, only, C.POPULATION_CSV if not only else None)
    else:
        main()
