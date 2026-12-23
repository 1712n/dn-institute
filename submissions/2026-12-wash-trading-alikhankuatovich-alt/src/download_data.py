"""Download and verify the issue #1236 trade execution dataset."""

from __future__ import annotations

import hashlib
from pathlib import Path
import sys
import requests

FILE_ID = "1TvQLS_0W6YV-oW1-b-FYUP-H0pt9Pjlh"
DOWNLOAD_URL = f"https://drive.usercontent.google.com/download?id={FILE_ID}&export=download&confirm=t"
EXPECTED_SHA256 = "4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414"

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_OUT = BASE_DIR / "data" / "xms-challenge-data.csv"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_dataset(out_path: Path = DEFAULT_OUT, force: bool = False) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists() and not force:
        actual = sha256_file(out_path)
        if actual == EXPECTED_SHA256:
            print(f"Dataset already present and verified: {out_path} ({actual[:12]}...)")
            return out_path
        print(f"Existing file checksum mismatch ({actual[:12]}...), re-downloading.")

    print(f"Downloading dataset to {out_path} ...")
    with requests.get(DOWNLOAD_URL, stream=True, timeout=120, headers={"User-Agent": "Mozilla/5.0"}) as resp:
        resp.raise_for_status()
        with out_path.open("wb") as f:
            for chunk in resp.iter_content(chunk_size=1 << 20):
                if chunk:
                    f.write(chunk)

    actual = sha256_file(out_path)
    if actual != EXPECTED_SHA256:
        raise ValueError(f"SHA-256 mismatch: expected {EXPECTED_SHA256}, got {actual}")
    print(f"Download complete and verified: {out_path} ({out_path.stat().st_size:,} bytes, sha256={actual[:12]}...)")
    return out_path


if __name__ == "__main__":
    force_flag = "--force" in sys.argv[1:]
    download_dataset(force=force_flag)
