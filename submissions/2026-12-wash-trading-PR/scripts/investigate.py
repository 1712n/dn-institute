"""Execution-only surveillance. Exact scaled integers for amounts; exploratory statistical controls.

Run from the project root: python scripts/investigate.py
No third-party detector is imported. Outputs are candidate evidence, not fraud labels.
"""
import csv
import hashlib
import json
from collections import Counter, defaultdict, deque
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import networkx as nx
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/investigation'
CACHE = ROOT / 'data/cache'
NS = 1_000_000_000
Q_SCALE, P_SCALE = 10, 10_000
QUOTE_SCALE = Q_SCALE * P_SCALE
HORIZONS = (1, 10, 60, 300, 3600, 86400)
SEED = 20261227


def write(name, rows, columns=None):
    rows = list(rows)
    if columns is None:
        if not rows:
            raise ValueError(f'Explicit schema needed for empty {name}')
        columns = list(rows[0])
    with (OUT / name).open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=columns)
        w.writeheader()
        w.writerows(rows)


def scaled(text, scale):
    value = Decimal(text) * scale
    result = int(value)
    if value != result:
        raise ValueError(f'Unsupported precision: {text}; adjust configured scales')
    return result


def amount(value, scale=Q_SCALE):
    return format(Decimal(int(value)) / scale, 'f')


def ratio(a, b):
    return float(a / b) if b else 0.0


def load():
    path = ROOT / 'data/raw/xms-challenge-data.csv'
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    cache = CACHE / 'surveillance.npz'
    if cache.exists():
        with np.load(cache) as c:
            if str(c['sha']) == digest:
                return {k: c[k] for k in c.files if k != 'sha'}, digest
    records = []
    with path.open(encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f):
            ts = row['time_exchange']
            if datetime.fromisoformat(ts).tzinfo is not None:
                raise ValueError('Explicit timezone needs separate treatment')
            t = int(np.datetime64(ts, 'ns').astype(np.int64))
            taker, maker = int(row['user_taker_id']), int(row['user_maker_id'])
            if str(taker) != row['user_taker_id'] or str(maker) != row['user_maker_id']:
                raise ValueError('Account IDs cannot be losslessly represented as integers')
            buy_side = row['taker_side'] == 'BUY'
            buyer, seller = (taker, maker) if buy_side else (maker, taker)
            records.append((t, scaled(row['base_amount'], Q_SCALE), scaled(row['price'], P_SCALE),
                            buyer, seller, maker, taker, int(buy_side)))
    values = np.asarray(records, dtype=np.int64)
    names = ['t', 'q', 'p', 'buyer', 'seller', 'maker', 'taker', 'side']
    data = {name: values[:, i].copy() for i, name in enumerate(names)}
    data['origin'] = np.asarray(int(np.datetime64(str(np.datetime64(int(data['t'][0]), 'ns'))[:10], 'ns').astype(np.int64)))
    CACHE.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(cache, **data, sha=np.asarray(digest))
    return data, digest


def grouped(keys):
    order = np.argsort(keys, kind='stable')
    splits = np.flatnonzero(np.diff(keys[order])) + 1
    return np.split(order, splits)


def stamp(d, idx):
    return str(np.datetime64(int(d['t'][idx]), 'ns'))


def account_features(d):
    n = int(max(d['buyer'].max(), d['seller'].max())) + 1
    buy, sell, quote = [np.zeros(n, dtype=np.int64) for _ in range(3)]
    np.add.at(buy, d['buyer'], d['q'])
    np.add.at(sell, d['seller'], d['q'])
    for ids in [d['buyer'], d['seller']]:
        np.add.at(quote, ids, d['q'] * d['p'])
    day = (d['t'] - d['origin']) // (86400 * NS)
    daily = np.zeros((n, 7), dtype=np.int64)
    np.add.at(daily, (d['buyer'], day), d['q'])
    np.add.at(daily, (d['seller'], day), -d['q'])
    all_accounts = np.concatenate([d['buyer'], d['seller']])
    all_indices = np.tile(np.arange(len(d['t'])), 2)
    account_indices = {}
    features = {}
    for group in grouped(all_accounts):
        user = int(all_accounts[group[0]])
        idx = np.sort(all_indices[group], kind='stable')
        account_indices[user] = idx
        unique_times = np.unique(d['t'][idx])
        phase = ((unique_times - d['origin']) % (300 * NS)).astype(float) / (300 * NS)
        resultant = abs(np.exp(phase * 2j * np.pi).mean())
        active_days = np.unique(day[idx])
        gross = int(buy[user] + sell[user])
        signed = np.where(d['buyer'][idx] == user, d['q'][idx], -d['q'][idx])
        _, starts = np.unique(d['t'][idx], return_index=True)
        # Timestamp bundles avoid inventing an inventory trajectory within tied fills.
        inventory = np.cumsum(np.add.reduceat(signed, starts), dtype=np.int64)
        partners = np.where(d['buyer'][idx] == user, d['seller'][idx], d['buyer'][idx])
        gaps = np.diff(unique_times) / NS
        features[user] = dict(account_id=user, executions=len(idx), unique_timestamps=len(unique_times),
            first_timestamp=stamp(d, idx[0]), last_timestamp=stamp(d, idx[-1]), active_days=len(active_days),
            buy_base=amount(buy[user]), sell_base=amount(sell[user]), net_base=amount(buy[user] - sell[user]),
            gross_base=amount(gross), notional_quote=amount(quote[user], QUOTE_SCALE),
            abs_net_to_gross=ratio(abs(buy[user] - sell[user]), gross),
            maker_share=float(np.mean(d['maker'][idx] == user)), distinct_counterparties=len(np.unique(partners)),
            exact_zero_active_days=int(np.count_nonzero(daily[user, active_days] == 0)),
            phase_300s_resultant=float(resultant), median_gap_seconds=float(np.median(gaps)) if len(gaps) else '',
            active_5minute_bins=len(np.unique((unique_times - d['origin']) // (300 * NS))),
            max_abs_relative_position_base=amount(np.max(np.abs(inventory))))
    write('account_features.csv', sorted(features.values(), key=lambda r: Decimal(r['notional_quote']), reverse=True))
    return features, account_indices, buy + sell


def fifo(d, idx, horizon, allow_ties=False, signs=None, retain=False):
    """Greedy two-direction capacity matching; no fill quantity reused within this run."""
    queues = [deque(), deque()]
    matched = matched_quote = 0
    allocations = []
    w = horizon * NS
    for offset, raw_i in enumerate(idx):
        i = int(raw_i)
        direction = int(d['buyer'][i] > d['seller'][i]) if signs is None else int(signs[offset])
        t, left = int(d['t'][i]), int(d['q'][i])
        opposite = queues[1 - direction]
        while opposite and t - int(d['t'][opposite[0][0]]) > w:
            opposite.popleft()
        while left and opposite:
            old, remaining = opposite[0]
            delta = t - int(d['t'][old])
            if delta == 0 and not allow_ties:
                break
            assert 0 <= delta <= w
            taken = min(left, remaining)
            matched += taken
            matched_quote += taken * (int(d['p'][old]) + int(d['p'][i]))
            if retain:
                allocations.append((old, i, taken, delta))
            left -= taken
            if taken == remaining:
                opposite.popleft()
            else:
                opposite[0][1] -= taken
        if left:
            queues[direction].append([i, left])
    return matched, matched_quote, allocations


def pair_features(d, account_gross):
    base = len(account_gross)
    lo, hi = np.minimum(d['buyer'], d['seller']), np.maximum(d['buyer'], d['seller'])
    keys = lo * base + hi
    features, pair_indices = {}, {}
    for counter, idx in enumerate(grouped(keys), 1):
        a, b = int(lo[idx[0]]), int(hi[idx[0]])
        pair_indices[a, b] = idx
        q = int(d['q'][idx].sum())
        aq = int(d['q'][idx][d['buyer'][idx] == a].sum())
        bq = int(d['q'][idx][d['buyer'][idx] == b].sum())
        times = np.unique(d['t'][idx])
        phase = ((times - d['origin']) % (300 * NS)).astype(float) / (300 * NS)
        row = dict(account_a=a, account_b=b, executions=len(idx), unique_timestamps=len(times), quantity_base=amount(q),
                   notional_quote=amount((d['q'][idx] * d['p'][idx]).sum(), QUOTE_SCALE),
                   account_a_buys_base=amount(aq), account_b_buys_base=amount(bq),
                   directional_imbalance=ratio(abs(aq - bq), q),
                   share_of_a_base=ratio(q, account_gross[a]), share_of_b_base=ratio(q, account_gross[b]),
                   active_days=len(np.unique((d['t'][idx] - d['origin']) // (86400 * NS))),
                   first_timestamp=stamp(d, idx[0]), last_timestamp=stamp(d, idx[-1]),
                   phase_300s_resultant=float(abs(np.exp(phase * 2j * np.pi).mean())))
        for horizon in HORIZONS:
            matched, notional, _ = fifo(d, idx, horizon)
            row[f'matched_leg_share_{horizon}s'] = ratio(2 * matched, q)
            row[f'matched_quote_{horizon}s'] = amount(notional, QUOTE_SCALE)
            assert 0 <= 2 * matched <= q
        features[a, b] = row
        if counter % 25000 == 0:
            print(f'Profiled {counter:,} pairs', flush=True)
    write('pair_features.csv', sorted(features.values(), key=lambda r: Decimal(r['notional_quote']), reverse=True))
    return features, pair_indices


def candidates(pairs):
    g = nx.Graph()
    rows = []
    for key, p in pairs.items():
        mutual = min(p['share_of_a_base'], p['share_of_b_base'])
        if p['executions'] >= 10 and p['directional_imbalance'] <= .2 and mutual >= .03:
            g.add_edge(*key)
        reasons = []
        if p['executions'] >= 30 and p['directional_imbalance'] <= .05 and mutual >= .1:
            reasons.append('mutual_concentration_and_balance')
        if p['executions'] >= 30 and p['unique_timestamps'] >= 10 and p['matched_leg_share_60s'] >= .5:
            reasons.append('frequent_short_horizon_reciprocity')
        if reasons:
            rows.append(dict(p, candidate_reasons=';'.join(reasons)))
    rows.sort(key=lambda p: (min(p['share_of_a_base'], p['share_of_b_base']), p['executions']), reverse=True)
    write('pair_leads.csv', rows)
    components = sorted((sorted(c) for c in nx.connected_components(g)), key=lambda c: (-len(c), c))
    return rows, components, g


def pair_sensitivity(d, leads, pair_indices):
    results, allocations = [], []
    for p in leads:
        key = p['account_a'], p['account_b']
        idx = pair_indices[key]
        # Identity of all original columns is equivalent to these six derived fields.
        seen, unique = set(), []
        for i in idx:
            fingerprint = tuple(int(d[f][i]) for f in ['t', 'q', 'p', 'maker', 'taker', 'side'])
            if fingerprint not in seen:
                seen.add(fingerprint)
                unique.append(i)
        for scenario, indices, allow_ties in [('all_strict', idx, False), ('dedup_strict', unique, False), ('all_ties_permitted', idx, True)]:
            total = sum(int(d['q'][i]) for i in indices)
            for horizon in HORIZONS:
                q, quote, matches = fifo(d, indices, horizon, allow_ties, retain=(scenario == 'all_strict' and horizon == 3600))
                results.append(dict(account_a=key[0], account_b=key[1], scenario=scenario, horizon_seconds=horizon,
                                    executions=len(indices), matched_base_one_leg=amount(q),
                                    matched_leg_share=ratio(2*q, total), matched_both_leg_quote=amount(quote, QUOTE_SCALE)))
                for first, second, quantity, delta in matches:
                    allocations.append(dict(account_a=key[0], account_b=key[1], first_source_row=first+2,
                        second_source_row=second+2, first_timestamp=stamp(d, first), second_timestamp=stamp(d, second),
                        first_buyer=int(d['buyer'][first]), second_buyer=int(d['buyer'][second]),
                        matched_base_one_leg=amount(quantity), lag_seconds=amount(delta, NS),
                        first_price=amount(d['p'][first], P_SCALE), second_price=amount(d['p'][second], P_SCALE),
                        matched_both_leg_quote=amount(quantity*(int(d['p'][first])+int(d['p'][second])), QUOTE_SCALE),
                        boundary='FIFO allocation; not proof these fungible units were reused'))
    write('pair_sensitivity.csv', results)
    write('bilateral_allocations.csv', allocations, ['account_a','account_b','first_source_row','second_source_row',
          'first_timestamp','second_timestamp','first_buyer','second_buyer','matched_base_one_leg','lag_seconds',
          'first_price','second_price','matched_both_leg_quote','boundary'])


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    print('Loading and verifying source precision', flush=True)
    d, digest = load()
    print('Profiling account chronology', flush=True)
    accounts, account_indices, account_gross = account_features(d)
    print('Profiling all observed account pairs', flush=True)
    pairs, pair_indices = pair_features(d, account_gross)
    leads, components, g = candidates(pairs)
    print(f'{len(leads)} pair leads; {len(components)} reciprocal components', flush=True)
    pair_sensitivity(d, leads, pair_indices)
    state = dict(source_sha256=digest, executions=len(d['t']), accounts=len(accounts), pairs=len(pairs),
                 horizons_seconds=HORIZONS, quantity_scale=Q_SCALE, price_scale=P_SCALE,
                 seed=SEED, pair_leads=len(leads), screened_graph_edges=g.number_of_edges(),
                 components=components,
                 exact_zero_accounts_30_plus=sum(Decimal(a['net_base'])==0 and a['executions']>=30 for a in accounts.values()))
    (OUT/'analysis_summary.json').write_text(json.dumps(state, indent=2), encoding='utf-8')
    print(json.dumps(state, indent=2), flush=True)


if __name__ == '__main__':
    main()
