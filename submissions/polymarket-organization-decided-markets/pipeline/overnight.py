"""Batch queue that pulled wallet histories for the top of the rankings, then the
lead profiles. It runs without supervision, with caps and a log.

  wait      only when the author's full rebuild (rebuild.py, not in this folder)
            was running: wait until it records its last step; skipped when
            data/rebuild_state.json does not exist
  wallets   pull full histories (collect_wallet.py) for the top wallets of the
            end and peak rankings, alternating between the two lists, skipping
            wallets already on disk. Stops at MAX_WALLETS, at DEADLINE_UTC (no
            new pull starts after it) or after MAX_CONSEC_FAIL failures in a row
  profile   profile_leads.py over every wallet on disk -> data/leads_profile.csv
            (the 95-event version is kept in data/v1_95events/)
  manifest  append SHA-256 rows for new wallet files to data/wallets_manifest.csv
  backup    one compressed copy of the wallet folder in the venv backup folder

The process asks Windows not to idle-sleep while it runs
(SetThreadExecutionState); the request ends when the process exits. It changes
no power setting.

Log: data/overnight.log. Usage: python overnight.py [--dry]
"""
import ctypes
import json
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

import config as C
from collect_wallet import main as pull_one
from check import sha256

LOG = C.DATA / "overnight.log"
DONE = C.DATA / "OVERNIGHT_DONE.txt"
REBUILD_STATE = C.DATA / "rebuild_state.json"
REBUILD_LOG = C.DATA / "rebuild.log"
WALLETS_MANIFEST = C.DATA / "wallets_manifest.csv"
BACKUP_DIR = C.TAPES.parent / "backup"
WAIT_CAP_H = 6
MAX_WALLETS = 300
MAX_CONSEC_FAIL = 10
DEADLINE_UTC = datetime(2026, 10, 28, 8, 0, tzinfo=timezone.utc)
ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001


def log(msg):
    line = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}"
    print(line, file=sys.stderr, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def wait_rebuild():
    if not REBUILD_STATE.exists():  # no rebuild of the author's running: nothing to wait for
        return
    t0 = time.time()
    seen = len(REBUILD_LOG.read_text(encoding="utf-8").splitlines()) if REBUILD_LOG.exists() else 0
    while True:
        done = json.loads(REBUILD_STATE.read_text(encoding="utf-8"))["done"] if REBUILD_STATE.exists() else []
        if "backup" in done:
            return
        new = REBUILD_LOG.read_text(encoding="utf-8").splitlines()[seen:] if REBUILD_LOG.exists() else []
        failed = [l for l in new if " FAILED " in l]
        if failed:
            raise RuntimeError(f"rebuild failed, overnight queue not started: {failed[-1]}")
        if time.time() - t0 > WAIT_CAP_H * 3600:
            raise RuntimeError(f"rebuild not finished after {WAIT_CAP_H} h")
        time.sleep(60)


def pulled_addresses():
    out = set()
    for p in C.WALLETS.glob("*_trades.parquet"):
        try:
            t = pd.read_parquet(p, columns=["proxy_wallet"])
            if len(t):
                out.add(t["proxy_wallet"].iloc[0].lower())
        except Exception:
            pass
    return out


def queue():
    """Top wallets of each ranking, alternating so both lists advance together."""
    lists = []
    for name in ("ranked.csv", "ranked_peak.csv"):
        p = C.DATA / name
        if p.exists():
            lists.append(pd.read_csv(p, dtype=str, usecols=["proxy_wallet"])["proxy_wallet"].str.lower().drop_duplicates().tolist())
        else:
            log(f"  {name} not found; queue uses the other ranking only")
    have = pulled_addresses()
    seen, out = set(have), []
    for i in range(max(map(len, lists)) if lists else 0):
        for lst in lists:
            if i < len(lst) and lst[i] not in seen:
                seen.add(lst[i])
                out.append((lst[i], i + 1))
        if len(out) >= MAX_WALLETS:
            break
    return out[:MAX_WALLETS], len(have)


def wallets():
    todo, have = queue()
    log(f"  wallets: {have} already on disk, {len(todo)} queued (cap {MAX_WALLETS}), "
        f"deepest rank reached {max((r for _, r in todo), default=0)}; no new pull after {DEADLINE_UTC:%H:%M} UTC")
    ok = fail = consec = 0
    for i, (w, rank) in enumerate(todo, 1):
        if datetime.now(timezone.utc) >= DEADLINE_UTC:
            log(f"  deadline reached after {ok} pulls; {len(todo) - i + 1} left in the queue")
            break
        t0 = time.time()
        try:
            pull_one(w, f"top_{w[2:12]}")
            ok += 1
            consec = 0
        except Exception as e:
            fail += 1
            consec += 1
            log(f"  {w[:12]} (rank {rank}) failed: {e}")
            if consec >= MAX_CONSEC_FAIL:
                log(f"  stopping: {MAX_CONSEC_FAIL} failures in a row (API down or rate limited?)")
                break
        if i % 10 == 0 or time.time() - t0 > 600:
            log(f"  {i}/{len(todo)} done ({ok} ok, {fail} failed); last {w[:12]} rank {rank} took {(time.time() - t0) / 60:.1f} min")
    log(f"  wallets: {ok} pulled, {fail} failed")


def profile():
    v1 = C.DATA / "v1_95events"
    src = C.DATA / "leads_profile.csv"
    if src.exists() and not (v1 / "leads_profile.csv").exists():
        (v1 / "leads_profile.csv").write_bytes(src.read_bytes())
    from profile_leads import main as profile_main
    profile_main()
    log(f"  profile: {len(pd.read_csv(src))} wallets in leads_profile.csv")


def manifest():
    m = pd.read_csv(WALLETS_MANIFEST)
    listed = set(m["file"])
    new = [{"file": p.name, "bytes": p.stat().st_size, "sha256": sha256(p)}
           for p in sorted(C.WALLETS.iterdir()) if p.is_file() and p.name not in listed]
    if new:
        pd.concat([m, pd.DataFrame(new)], ignore_index=True).to_csv(WALLETS_MANIFEST, index=False)
    log(f"  manifest: {len(new)} files added, {len(m) + len(new)} listed")


def backup():
    BACKUP_DIR.mkdir(exist_ok=True)
    zp = BACKUP_DIR / f"wallets_{datetime.now(timezone.utc):%Y%m%d}.zip"
    files = sorted(p for p in C.WALLETS.iterdir() if p.is_file())
    with zipfile.ZipFile(zp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in files:
            z.write(f, arcname=f.name)
        z.write(WALLETS_MANIFEST, arcname="wallets_manifest.csv")
    with zipfile.ZipFile(zp) as z:
        bad = z.testzip()
        n = len(z.infolist()) - 1
    if bad or n != len(files):
        raise RuntimeError(f"wallet backup check failed: bad member {bad}, {n} of {len(files)} files")
    log(f"  backup: {zp} ({zp.stat().st_size / 1e6:.0f} MB, {n} files, CRC verified)")


STEPS = [("wait", wait_rebuild), ("wallets", wallets), ("profile", profile), ("manifest", manifest), ("backup", backup)]


def main():
    if "--dry" in sys.argv:
        todo, have = queue()
        print(f"{have} on disk; {len(todo)} queued; first 10: {todo[:10]}")
        return
    held = ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    log(f"overnight start; idle-sleep hold {'on' if held else 'NOT granted'}")
    for name, fn in STEPS:
        t0 = time.time()
        log(f"step {name} ...")
        try:
            fn()
        except Exception as e:
            log(f"step {name} FAILED after {(time.time() - t0) / 60:.1f} min: {e}")
            sys.exit(1)
        log(f"step {name} done in {(time.time() - t0) / 60:.1f} min")
    DONE.write_text(f"overnight queue finished {datetime.now(timezone.utc).isoformat(timespec='seconds')}; see overnight.log\n",
                    encoding="utf-8")
    log("overnight complete")


if __name__ == "__main__":
    main()
