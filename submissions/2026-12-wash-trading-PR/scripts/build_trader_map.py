"""Build a standalone offline trader network from the normalized account/pair aggregates."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    with (ROOT / 'outputs/accounts.csv').open(encoding='utf-8', newline='') as f:
        accounts = list(csv.DictReader(f))
    index = {a['account_id']: i for i, a in enumerate(accounts)}
    nodes = []
    for a in accounts:
        nodes.append([
            a['account_id'], float(a['quote_notional_involving_account']), int(a['executions']),
            int(a['maker_executions']), int(a['distinct_counterparties']), float(a['buy_base']),
            float(a['sell_base']), index[a['top_counterparty']], float(a['top_counterparty_base_share'])
        ])
    edges = []
    with (ROOT / 'outputs/account_pairs.csv').open(encoding='utf-8', newline='') as f:
        for p in csv.DictReader(f):
            edges.append([index[p['account_a']], index[p['account_b']], float(p['notional_quote']),
                          int(p['executions']), float(p['quantity_base']), float(p['account_a_buys_base']),
                          float(p['account_b_buys_base'])])
    summary = json.loads((ROOT / 'outputs/summary.json').read_text(encoding='utf-8'))
    payload = {'nodes': nodes, 'edges': edges,
               'totalQuote': float(summary['total_quote_notional']), 'executions': summary['valid_rows'],
               'sourceSha256': summary['source_sha256']}
    group_path = ROOT / 'outputs/investigation/group_features.csv'
    payload['investigationGroups'] = []
    if group_path.exists():
        with group_path.open(encoding='utf-8', newline='') as f:
            for group in csv.DictReader(f):
                payload['investigationGroups'].append(dict(
                    id=group['group_id'], members=group['members'].split('|'),
                    fills=int(group['internal_executions']), expected=float(group['expected_internal_executions']),
                    internalBaseShare=float(group['internal_fraction_of_member_gross_base']),
                    quote=float(group['internal_notional_quote'])))
    payload['behavioralEdges'] = []
    extension = ROOT / 'outputs/extended/compensation_groups.csv'
    if extension.exists():
        with extension.open(encoding='utf-8', newline='') as f:
            for group in csv.DictReader(f):
                if group['group_id'] in ['G02','G04']:
                    continue
                payload['investigationGroups'].append(dict(id=group['group_id'],kind='behavioral',
                    members=group['members'].split('|'),observedNetBase=group['all_activity_observed_net_base']))
        with (ROOT/'outputs/extended/coordination_relationships.csv').open(encoding='utf-8',newline='') as f:
            for r in csv.DictReader(f):
                if r['temporal_confirmation']!='1':continue
                payload['behavioralEdges'].append(dict(a=index[r['leader_account']],b=index[r['follower_account']],
                    matches=int(r['isolated_matches']),lag=float(r['median_lag_seconds']),pattern=r['pattern'],
                    globalReferenceExceeded=r['exceeds_full_scan_temporal_reference']=='1',case=r['relationship_id']))
    template = (ROOT / 'scripts/trader_map.template.html').read_text(encoding='utf-8')
    encoded = json.dumps(payload, separators=(',', ':'), ensure_ascii=True).replace('<', '\\u003c')
    assert template.count('/*__TRADER_DATA__*/') == 1
    destination = ROOT / 'outputs/trader-map.html'
    destination.write_text(template.replace('/*__TRADER_DATA__*/', encoded), encoding='utf-8')
    print(f'Built {destination}: {len(nodes):,} accounts, {len(edges):,} relationships; {destination.stat().st_size:,} bytes')


if __name__ == '__main__':
    main()
