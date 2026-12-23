"""Read the fixed challenge extract and retain exact source line references."""

import csv
import hashlib
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
from itertools import groupby
from typing import NamedTuple

SHA256 = "4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414"
START = datetime(2026, 9, 21)
DAY = 86_400_000
SPLIT = 3 * DAY


class Fill(NamedTuple):
    line: int
    ms: int
    price: int  # 0.0001 quote per base
    qty: int  # signed taker change in tenths of a base unit
    taker: int
    maker: int


def read_tape(path):
    with path.open("rb") as f:
        actual = hashlib.file_digest(f, "sha256").hexdigest()
        if actual != SHA256:
            raise ValueError(f"Expected the unmodified issue #1236 CSV with SHA-256 {SHA256}, got {actual}.")
    tape = []
    with path.open(encoding="utf-8", newline="") as f:
        rows = csv.reader(f)
        next(rows)
        for line, (stamp, price, size, side, taker, maker) in enumerate(rows, 2):
            delta = datetime.fromisoformat(stamp) - START
            ms = delta // timedelta(milliseconds=1)
            p, q = Decimal(price) * 10000, Decimal(size) * 10
            if (not stamp.endswith("0000") or ms < 0 or ms >= 7 * DAY
                    or (tape and ms < tape[-1].ms) or side not in ("BUY", "SELL")
                    or p != int(p) or q != int(q) or min(p, q) <= 0):
                raise ValueError(f"Unexpected data at line {line}")
            tape.append(Fill(line, ms, int(p), int(q) if side == "BUY" else -int(q),
                             int(taker), int(maker)))
    return tape


def batches(tape):
    # Rows for one taker need not be contiguous inside a timestamp.
    for _, rows in groupby(tape, key=lambda x: x.ms):
        groups = defaultdict(list)
        for x in rows:
            groups[x.taker, x.qty > 0].append(x)
        yield from groups.values()


def write_csv(path, columns, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(columns.split())
        writer.writerows(rows)


def lines(values):
    return " ".join(map(str, values))


def base(tenths):
    return f"{tenths / 10:.1f}"


def timestamp(ms):
    return (START + timedelta(milliseconds=ms)).isoformat(timespec="milliseconds")
