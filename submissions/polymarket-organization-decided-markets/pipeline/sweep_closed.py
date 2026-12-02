"""Complete event sweep by keyset pagination.

Two defects in the Phase 0 sweep (phase0/data/sweep_events.js), both found on
2026-10-26 while checking why the P2P Protocol MetaDAO sale (an in-window case
whose team admitted betting on it) was missing:

1. Silent truncation. Gamma's /events refuses offsets above 2,100 with HTTP
   422 "offset too large, use /events/keyset". The Phase 0 script read the
   error body as "no more data" and stopped at exactly 2,100 events, ordered
   by volume, so every lower-volume event in the window was dropped.
2. Wrong date field. It selected on endDate inside the window. Many events
   carry a placeholder endDate well after the real resolution (P2P: endDate
   2026-07-01, closedTime 2026-04-01).

This sweep walks /events/keyset (cursor: after_cursor) over every closed event
with volume at or above MIN_EVENT_VOLUME and keeps those whose endDate or
closedTime falls inside the window, recording which. Output:
phase0/data/events_window_v2.jsonl, same schema as events_window.jsonl plus
"in_by" (end, closed, or both).
"""
import json
import sys
import time

import requests

import config as C

OUT = C.ROOT / "phase0" / "data" / "events_window_v2.jsonl"
LIMIT = 500


def get(session, params):
    for attempt in range(6):
        try:
            r = session.get(f"{C.GAMMA}/events/keyset", params=params, timeout=C.TIMEOUT)
            if r.status_code == 200:
                return r.json()
            print(f"  HTTP {r.status_code}: {r.text[:120]}", file=sys.stderr)
        except requests.RequestException as e:
            print(f"  {e}", file=sys.stderr)
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"keyset page failed after retries: {params}")


def slim(e, in_by):
    return {"id": e.get("id"), "slug": e.get("slug"), "title": e.get("title"), "volume": e.get("volume"),
            "startDate": e.get("startDate"), "endDate": e.get("endDate"), "closedTime": e.get("closedTime"),
            "negRisk": e.get("negRisk"), "tags": [t.get("slug") for t in e.get("tags") or []],
            "nMarkets": len(e.get("markets") or []), "in_by": in_by,
            "markets": [{"id": m.get("id"), "q": m.get("question"), "cid": m.get("conditionId"),
                         "vol": m.get("volumeNum"), "end": m.get("endDate"), "closedTime": m.get("closedTime"),
                         "outcomes": m.get("outcomes"), "prices": m.get("outcomePrices"),
                         "umaStatus": m.get("umaResolutionStatus")} for m in e.get("markets") or []]}


def in_window(ts):
    return isinstance(ts, str) and C.WINDOW_START[:10] <= ts[:10] < C.WINDOW_END[:10]


def main():
    s = requests.Session()
    s.headers["User-Agent"] = "dn-1222-study"
    params = {"closed": "true", "volume_min": C.MIN_EVENT_VOLUME, "limit": LIMIT}
    seen = kept = pages = 0
    cursor = None
    with open(OUT, "w", encoding="utf-8") as f:
        while True:
            p = dict(params, **({"after_cursor": cursor} if cursor else {}))
            j = get(s, p)
            evs = j.get("events") or []
            pages += 1
            for e in evs:
                seen += 1
                by_end, by_closed = in_window(e.get("endDate")), in_window(e.get("closedTime"))
                if by_end or by_closed:
                    f.write(json.dumps(slim(e, "both" if by_end and by_closed else ("end" if by_end else "closed"))) + "\n")
                    kept += 1
            cursor = j.get("next_cursor")
            if pages % 10 == 0:
                print(f"  page {pages}: seen {seen}, kept {kept}", file=sys.stderr)
            if not evs or not cursor:
                break
    print(f"done: {pages} pages, {seen} closed events with volume >= {C.MIN_EVENT_VOLUME:,}, "
          f"{kept} in window -> {OUT}", file=sys.stderr)


if __name__ == "__main__":
    main()
