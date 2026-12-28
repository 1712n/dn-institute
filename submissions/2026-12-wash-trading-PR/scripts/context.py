"""Reproduce the descriptive chart and selected-pair context; no statistical classifier."""
import csv
import json
from collections import Counter
from datetime import datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs'


def read(name):
    with (OUT / name).open(newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


pairs = read('account_pairs.csv')
# Exploratory screen: weekly balance plus repetition, not an accusation or a calibrated threshold.
selected = [r for r in pairs if int(r['executions']) >= 100 and r['directional_imbalance']
            and Decimal(r['directional_imbalance']) < Decimal('.01')]
with (OUT / 'balanced_pair_screen.csv').open('w', newline='', encoding='utf-8') as f:
    writer = csv.DictWriter(f, fieldnames=list(pairs[0]))
    writer.writeheader()
    writer.writerows(selected)

focus_ids = {'58', '8240'}
focus = []
with (ROOT / 'data/normalized/trades.csv').open(newline='', encoding='utf-8') as f:
    for r in csv.DictReader(f):
        if {r['buyer_account_id'], r['seller_account_id']} == focus_ids:
            focus.append(r)
with (OUT / 'pair_58_8240_executions.csv').open('w', newline='', encoding='utf-8') as f:
    writer = csv.DictWriter(f, fieldnames=list(focus[0]))
    writer.writeheader()
    writer.writerows(focus)
stats = Counter()
for metric in ['adjacent_pair_events', 'reverse_direction', 'reverse_equal_quantity_price',
               'reverse_equal_quantity_price_within_1_second',
               'reverse_equal_quantity_price_within_60_seconds']:
    stats[metric] = 0
for a, b in zip(focus, focus[1:]):
    dt = (datetime.fromisoformat(b['timestamp_exchange']) - datetime.fromisoformat(a['timestamp_exchange'])).total_seconds()
    reverse = a['buyer_account_id'] == b['seller_account_id']
    same_quantity = Decimal(a['quantity_base']) == Decimal(b['quantity_base'])
    same_price = Decimal(a['price_quote_per_base']) == Decimal(b['price_quote_per_base'])
    stats['adjacent_pair_events'] += 1
    if reverse:
        stats['reverse_direction'] += 1
    if reverse and same_quantity and same_price:
        stats['reverse_equal_quantity_price'] += 1
        if dt <= 1:
            stats['reverse_equal_quantity_price_within_1_second'] += 1
        if dt <= 60:
            stats['reverse_equal_quantity_price_within_60_seconds'] += 1
result = {'pair': ['58', '8240'], 'executions': len(focus), 'screen_pairs': len(selected),
          'adjacency_scope': 'Consecutive executions within this pair, not necessarily consecutive market executions. Overlapping transitions are not independent round trips.',
          'counts': dict(stats)}
(OUT / 'pair_58_8240_context.json').write_text(json.dumps(result, indent=2), encoding='utf-8')

days = read('daily.csv')
peak = max(Decimal(r['notional_quote']) for r in days)
svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="860" height="390" viewBox="0 0 860 390">',
       '<rect width="860" height="390" fill="#fff"/>',
       '<g font-family="Arial,sans-serif" fill="#183046">',
       '<text x="28" y="30" font-size="20">Controvalore giornaliero osservato</text>',
       '<text x="28" y="54" font-size="13">Milioni di unità quote; valuta e fuso orario non specificati</text>']
for i, r in enumerate(days):
    x = 55 + i * 110
    value = Decimal(r['notional_quote'])
    h = float(value / peak) * 220
    svg.extend([f'<rect x="{x}" y="{300-h:.1f}" width="70" height="{h:.1f}" fill="#217d9b"/>',
                f'<text x="{x}" y="{290-h:.1f}" font-size="13">{float(value/1000000):.2f}</text>',
                f'<text x="{x}" y="322" font-size="13">{r["date"][5:]}</text>'])
svg.extend(['<text x="28" y="365" font-size="12">Fonte: CSV challenge; ogni esecuzione conteggiata una volta. Nessuna deduplicazione.</text>', '</g></svg>'])
(OUT / 'daily_notional.svg').write_text('\n'.join(svg), encoding='utf-8')
print(json.dumps(result, indent=2))
