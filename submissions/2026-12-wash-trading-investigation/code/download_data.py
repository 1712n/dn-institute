"""Download and verify the Issue #1236 trade execution dataset (xms-challenge-data.csv)."""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
import urllib.request
from pathlib import Path

GDRIVE_FILE_ID = "1TvQLS_0W6YV-oW1-b-FYUP-H0pt9Pjlh"
DOWNLOAD_URL = (
    f"https://drive.usercontent.google.com/download"
    f"?id={GDRIVE_FILE_ID}&export=download&confirm=t"
)
EXPECTED_BYTES = 34_417_375
EXPECTED_SHA256 = "4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def download_dataset(dest: Path, force: bool = False) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and not force:
        digest = sha256_file(dest)
        if digest == EXPECTED_SHA256 and dest.stat().st_size == EXPECTED_BYTES:
            print(f"Verified existing dataset: {dest} (sha256={digest[:16]}...)")
            return dest
        print(f"Existing file checksum mismatch ({digest}); re-downloading...")

    print(f"Downloading xms-challenge-data.csv to {dest} ...")
    req = urllib.request.Request(DOWNLOAD_URL, headers={"User-Agent": "Mozilla/5.0"})
    tmp = dest.with_suffix(".csv.tmp")
    with urllib.request.urlopen(req, timeout=120) as resp, tmp.open("wb") as out:
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)

    # Verify the download before it replaces the target, so a bad download never overwrites a file
    size = tmp.stat().st_size
    digest = sha256_file(tmp)
    if size != EXPECTED_BYTES or digest != EXPECTED_SHA256:
        tmp.unlink()
        raise RuntimeError(
            f"Dataset integrity check failed: got size={size} sha256={digest}, "
            f"expected size={EXPECTED_BYTES} sha256={EXPECTED_SHA256}"
        )
    os.replace(tmp, dest)
    print(f"Download verified: {size:,} bytes, sha256={digest}")
    return dest


def main() -> int:
    default_dest = Path(__file__).resolve().parent.parent / "raw_data" / "xms-challenge-data.csv"
    parser = argparse.ArgumentParser(description="Download and verify xms-challenge-data.csv")
    parser.add_argument("--output", type=Path, default=default_dest, help="Destination CSV path")
    parser.add_argument("--force", action="store_true", help="Re-download even if verified file exists")
    args = parser.parse_args()
    download_dataset(args.output, force=args.force)
    return 0


if __name__ == "__main__":
    sys.exit(main())
