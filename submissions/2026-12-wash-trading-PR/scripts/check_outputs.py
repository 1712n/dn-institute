"""Reconcile normalized executions against independently recomputed raw totals."""
import csv
import json
from decimal import Decimal
from pathlib import Path

root = Path(__file__).resolve().parents[1]
summary = json.loads((root / 'outputs/summary.json').read_text())
assert summary['quarantined_rows'] == 0, 'Review quarantine before reconciling this dataset'
count = 0
base = quote = Decimal(0)
with (root / 'data/raw/xms-challenge-data.csv').open(newline='', encoding='utf-8-sig') as f, \
        (root / 'data/normalized/trades.csv').open(newline='', encoding='utf-8') as g:
    raw, normalized = csv.DictReader(f), csv.DictReader(g)
    for count, r in enumerate(raw, 1):
        n = next(normalized)
        assert int(n['source_row']) == count + 1
        assert n['timestamp_exchange'] == r['time_exchange']
        assert n['taker_account_id'] == r['user_taker_id']
        assert n['maker_account_id'] == r['user_maker_id']
        assert Decimal(n['price_quote_per_base']) == Decimal(r['price'])
        assert Decimal(n['quantity_base']) == Decimal(r['base_amount'])
        expected_buyer = r['user_taker_id'] if r['taker_side'] == 'BUY' else r['user_maker_id']
        expected_seller = r['user_maker_id'] if r['taker_side'] == 'BUY' else r['user_taker_id']
        assert n['buyer_account_id'] == expected_buyer
        assert n['seller_account_id'] == expected_seller
        base += Decimal(r['base_amount'])
        value = Decimal(r['price']) * Decimal(r['base_amount'])
        quote += value
        assert Decimal(n['notional_quote']) == value
    assert next(normalized, None) is None
assert count == summary['input_rows'] == summary['valid_rows']
assert base == Decimal(summary['total_base_volume'])
assert quote == Decimal(summary['total_quote_notional'])
with (root / 'outputs/accounts.csv').open(newline='', encoding='utf-8') as f:
    accounts = list(csv.DictReader(f))
assert sum(Decimal(r['buy_base']) for r in accounts) == base
assert sum(Decimal(r['sell_base']) for r in accounts) == base
with (root / 'outputs/account_pairs.csv').open(newline='', encoding='utf-8') as f:
    pairs = list(csv.DictReader(f))
assert sum(int(r['executions']) for r in pairs) == count
assert sum(Decimal(r['notional_quote']) for r in pairs) == quote
print(f'PASS: {count:,} rows; exact raw/normalized reconciliation, buyer/seller mapping and aggregate conservation.')
