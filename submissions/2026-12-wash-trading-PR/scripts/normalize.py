"""Lossless decimal normalization and preliminary execution-data profiling (stdlib only)."""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_COLUMNS = ['time_exchange', 'price', 'base_amount', 'taker_side', 'user_taker_id', 'user_maker_id']


def number(value):
    return format(value, 'f')


def write_csv(path, columns, rows):
    with path.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=ROOT / 'data/raw/xms-challenge-data.csv')
    args = parser.parse_args()
    out = ROOT / 'outputs'
    normalized = ROOT / 'data/normalized'
    out.mkdir(parents=True, exist_ok=True)
    normalized.mkdir(parents=True, exist_ok=True)
    fingerprints = Counter()
    invalid = []
    input_rows = 0
    # A separate validation pass allows duplicate flags without deleting executions.
    with args.input.open(newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != SOURCE_COLUMNS:
            raise ValueError(f'Unexpected schema: {reader.fieldnames}')
        for source_row, row in enumerate(reader, 2):
            input_rows += 1
            errors = []
            if None in row or any(row.get(k) is None for k in SOURCE_COLUMNS):
                errors.append('malformed CSV row')
            else:
                try:
                    datetime.fromisoformat(row['time_exchange'])
                except ValueError:
                    errors.append('invalid timestamp')
                for field in ['price', 'base_amount']:
                    try:
                        v = Decimal(row[field])
                        if not v.is_finite() or v <= 0:
                            errors.append(f'{field} must be finite and positive')
                    except InvalidOperation:
                        errors.append(f'invalid {field}')
                if row['taker_side'] not in ['BUY', 'SELL']:
                    errors.append('unknown taker side')
                if not row['user_taker_id'] or not row['user_maker_id']:
                    errors.append('missing account ID')
            if errors:
                invalid.append({'source_row': source_row, 'reason': '; '.join(errors),
                                'raw_json': json.dumps(row)})
            else:
                fingerprints[tuple(row[k] for k in SOURCE_COLUMNS)] += 1
    invalid_rows = {r['source_row'] for r in invalid}
    write_csv(out / 'quarantined_rows.csv', ['source_row', 'reason', 'raw_json'], invalid)
    def account():
        return {'fills': 0, 'buy': Decimal(0), 'sell': Decimal(0), 'notional': Decimal(0),
                'maker': 0, 'taker': 0, 'self': 0, 'partners': Counter()}
    accounts = defaultdict(account)
    pairs = defaultdict(lambda: {'fills': 0, 'base': Decimal(0), 'quote': Decimal(0),
                                'a_buys': Decimal(0), 'b_buys': Decimal(0)})
    days = defaultdict(lambda: {'fills': 0, 'base': Decimal(0), 'quote': Decimal(0), 'self': 0})
    times = Counter()
    sides = Counter()
    total_base = total_quote = self_base = self_quote = Decimal(0)
    self_count = backward = 0
    first = last = previous = None
    columns = ['execution_ref', 'source_row', 'timestamp_exchange', 'timezone_status',
               'price_quote_per_base', 'quantity_base', 'notional_quote', 'taker_side',
               'taker_account_id', 'maker_account_id', 'buyer_account_id', 'seller_account_id',
               'is_self_trade', 'identical_source_row_count']
    with args.input.open(newline='', encoding='utf-8-sig') as f, \
            (normalized / 'trades.csv').open('w', newline='', encoding='utf-8') as target, \
            (out / 'self_trades.csv').open('w', newline='', encoding='utf-8') as self_file:
        writer = csv.DictWriter(target, fieldnames=columns)
        self_writer = csv.DictWriter(self_file, fieldnames=columns)
        writer.writeheader()
        self_writer.writeheader()
        for source_row, r in enumerate(csv.DictReader(f), 2):
            if source_row in invalid_rows:
                continue
            t, p, q, side, taker, maker = (r[k] for k in SOURCE_COLUMNS)
            price, quantity = Decimal(p), Decimal(q)
            quote = price * quantity
            dt = datetime.fromisoformat(t)
            first = min(first, t) if first else t
            last = max(last, t) if last else t
            backward += int(previous is not None and dt < previous)
            previous = dt
            buyer, seller = (taker, maker) if side == 'BUY' else (maker, taker)
            is_self = buyer == seller
            record = dict(zip(columns, [f'row-{source_row}', source_row, t,
                         'unspecified' if dt.tzinfo is None else 'explicit', number(price),
                         number(quantity), number(quote), side, taker, maker, buyer, seller,
                         int(is_self), fingerprints[tuple(r[k] for k in SOURCE_COLUMNS)]]))
            writer.writerow(record)
            if is_self:
                self_writer.writerow(record)
                self_count += 1
                self_base += quantity
                self_quote += quote
            total_base += quantity
            total_quote += quote
            sides[side] += 1
            times[t] += 1
            day = days[t[:10]]
            day['fills'] += 1
            day['base'] += quantity
            day['quote'] += quote
            day['self'] += int(is_self)
            for user in {buyer, seller}:
                a = accounts[user]
                a['fills'] += 1
                a['notional'] += quote
                a['maker'] += int(user == maker)
                a['taker'] += int(user == taker)
                a['self'] += int(is_self)
                a['partners'][seller if user == buyer else buyer] += quantity
            accounts[buyer]['buy'] += quantity
            accounts[seller]['sell'] += quantity
            a, b = sorted([buyer, seller])
            pair = pairs[a, b]
            pair['fills'] += 1
            pair['base'] += quantity
            pair['quote'] += quote
            pair['a_buys' if buyer == a else 'b_buys'] += quantity
    valid = input_rows - len(invalid)
    summary = {
        'source_url': 'https://github.com/1712n/dn-institute/issues/1236',
        'dataset_url': 'https://drive.google.com/file/d/1TvQLS_0W6YV-oW1-b-FYUP-H0pt9Pjlh/view',
        'source_sha256': hashlib.sha256(args.input.read_bytes()).hexdigest(),
        'source_md5': hashlib.md5(args.input.read_bytes()).hexdigest(),
        'input_rows': input_rows, 'valid_rows': valid, 'quarantined_rows': len(invalid),
        'start_timestamp': first, 'end_timestamp': last, 'accounts': len(accounts),
        'account_pairs_including_self': len(pairs), 'source_order_backward_steps': backward,
        'taker_side_counts': dict(sides), 'total_base_volume': number(total_base),
        'total_quote_notional': number(total_quote), 'self_trade_count': self_count,
        'self_trade_base_volume': number(self_base), 'self_trade_quote_notional': number(self_quote),
        'identical_row_groups': sum(n > 1 for n in fingerprints.values()),
        'rows_in_identical_groups': sum(n for n in fingerprints.values() if n > 1),
        'identical_rows_beyond_first': sum(n - 1 for n in fingerprints.values()),
        'distinct_timestamps': len(times), 'max_fills_same_timestamp': max(times.values(), default=0),
        'timezone_policy': 'Preserve source ISO timestamp including all fractional digits; no timezone inferred.',
        'volume_policy': 'Each execution counted once market-wide; account buy and sell turnover counts both legs of self trades.'
    }
    (out / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    account_rows = []
    for user, a in accounts.items():
        gross = a['buy'] + a['sell']
        partner, partner_volume = a['partners'].most_common(1)[0]
        # Counterparty denominator counts each execution once, including self executions.
        partner_total = sum(a['partners'].values())
        account_rows.append(dict(account_id=user, executions=a['fills'], buy_base=number(a['buy']),
            sell_base=number(a['sell']), net_base=number(a['buy'] - a['sell']),
            gross_base=number(gross), abs_net_to_gross=number(abs(a['buy'] - a['sell']) / gross),
            quote_notional_involving_account=number(a['notional']), maker_executions=a['maker'],
            taker_executions=a['taker'], self_trade_executions=a['self'],
            distinct_counterparties=len(a['partners']), top_counterparty=partner,
            top_counterparty_base_share=number(partner_volume / partner_total)))
    account_rows.sort(key=lambda r: Decimal(r['quote_notional_involving_account']), reverse=True)
    write_csv(out / 'accounts.csv', list(account_rows[0]), account_rows)
    pair_rows = []
    for (a, b), p in pairs.items():
        pair_rows.append(dict(account_a=a, account_b=b, executions=p['fills'],
            quantity_base=number(p['base']), notional_quote=number(p['quote']),
            account_a_buys_base=number(p['a_buys']), account_b_buys_base=number(p['b_buys']),
            directional_imbalance=(number(abs(p['a_buys'] - p['b_buys']) / p['base']) if a != b else ''),
            is_self_pair=int(a == b)))
    pair_rows.sort(key=lambda r: Decimal(r['notional_quote']), reverse=True)
    write_csv(out / 'account_pairs.csv', list(pair_rows[0]), pair_rows)
    daily_rows = [dict(date=d, executions=v['fills'], quantity_base=number(v['base']),
                       notional_quote=number(v['quote']), self_trade_executions=v['self'])
                  for d, v in sorted(days.items())]
    write_csv(out / 'daily.csv', list(daily_rows[0]), daily_rows)
    print(json.dumps(summary, indent=2))
    print('TOP ACCOUNTS:', json.dumps(account_rows[:10]))
    print('TOP PAIRS:', json.dumps(pair_rows[:10]))


if __name__ == '__main__':
    main()
