"""Verify the post-review computations and source-linked outside witnesses, without running peer code."""
import csv
import hashlib
import json
from decimal import Decimal

import numpy as np

from investigate import ROOT,Q_SCALE,QUOTE_SCALE,load

DIR=ROOT/'outputs/benchmark'


def read(name):
    with (DIR/name).open(encoding='utf-8',newline='') as f:
        return list(csv.DictReader(f))


def main():
    d,digest=load()
    summary=json.loads((DIR/'followup_checks.json').read_text())
    assert summary['source_sha256']==digest
    selected=set(summary['anchor_screen']['selected_accounts'])
    witnesses=read('provenance_row_witnesses.csv')
    linked=0
    for r in witnesses:
        a=int(r['source_row'])-2
        assert int(d['maker'][a]) in selected or int(d['taker'][a]) in selected
        if not r['outside_witness_source_row']:
            continue
        b=int(r['outside_witness_source_row'])-2
        for f in ['t','p','side']:
            assert d[f][a]==d[f][b]
        assert d['maker'][a]!=d['maker'][b] and d['taker'][a]!=d['taker'][b]
        assert int(d['maker'][b]) not in selected and int(d['taker'][b]) not in selected
        linked+=1
    assert linked==summary['anchor_screen']['rows_with_outside_witness']
    blocks=read('exact_disjoint_reversals.csv')
    used=set()
    for r in blocks:
        a,b=int(r['first_source_row'])-2,int(r['second_source_row'])-2
        assert a not in used and b not in used
        used.update([a,b])
        assert d['q'][a]==d['q'][b]
        assert d['buyer'][a]==d['seller'][b] and d['seller'][a]==d['buyer'][b]
        assert d['t'][a]<d['t'][b]
    assert len(used)==474
    group_ids={'G02':{248,1515,1818,2935,4476,6435,6524,7375,9812,10189},'G04':{58,8240}}
    ledgers=read('pooled_ledgers.csv')
    for r in ledgers:
        if r['scenario']!='all':
            continue
        ids=group_ids[r['group_id']]
        # Independent external-only ledger: internal quantities and cash cancel and are excluded outright.
        net=cash=0
        for i in range(len(d['t'])):
            buy,sell=int(d['buyer'][i]) in ids,int(d['seller'][i]) in ids
            if buy==sell:
                continue
            direction=1 if buy else -1
            net+=direction*int(d['q'][i])
            cash-=direction*int(d['q'][i])*int(d['p'][i])
        assert Decimal(r['pooled_net_base'])==Decimal(net)/Q_SCALE
        assert Decimal(r['observed_quote_cashflow'])==Decimal(cash)/QUOTE_SCALE
        for maker_bps,taker_bps in [(0,2),(2,5),(-1,1)]:
            fee=(Decimal(r['maker_leg_quote'])*maker_bps+Decimal(r['taker_leg_quote'])*taker_bps)/10000
            expected=Decimal(r['relative_marked_trading_result_quote'])-fee
            assert expected==Decimal(r[f'result_maker_{maker_bps}_taker_{taker_bps}_bps_quote'])
    snapshot=json.loads((ROOT/'docs/benchmark/prior-analysis-manifest.json').read_text())
    for original,copy in [('INVESTIGATION_REPORT.md','docs/benchmark/pre-review-report.md'),('outputs/investigation/findings.csv','docs/benchmark/pre-review-findings.csv')]:
        key=original if original in snapshot['sha256'] else original.replace('/','\\')
        assert hashlib.sha256((ROOT/copy).read_bytes()).hexdigest()==snapshot['sha256'][key]
    verdict=dict(status='PASS',source_sha256=digest,outside_witness_links_verified=linked,
        disjoint_pair_blocks_verified=len(blocks),pre_review_snapshots_verified=2,
        checks=['outside witnesses match time/price/side and change both accounts','outside witness accounts exclude all screen hits',
                '237 exact opposite blocks consume 474 distinct source rows','external-only pooled cash and inventory reconcile',
                'illustrative fee arithmetic reconciles','pre-review snapshots match frozen hashes'],
        limitation='Verification of computation, not an attribution of copying, synthetic data, ownership, intent or actual venue fees')
    (DIR/'verification.json').write_text(json.dumps(verdict,indent=2),encoding='utf-8')
    print(json.dumps(verdict,indent=2))


if __name__=='__main__':
    main()
