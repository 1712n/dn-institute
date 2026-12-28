"""Verify source references, chronology, exact amounts and capacity constraints of the emitted evidence."""
import csv
import json
from collections import Counter, defaultdict
from decimal import Decimal

import numpy as np

from investigate import ROOT, OUT, NS, Q_SCALE, QUOTE_SCALE, load, fifo
from investigate_groups import triangles, read


def synthetic_checks():
    d=dict(t=np.asarray([0,NS,2*NS]),q=np.asarray([10,6,8]),p=np.asarray([100,101,102]),
           buyer=np.asarray([2,1,1]),seller=np.asarray([1,2,2]))
    assert fifo(d,[0,1,2],2)[0]==10
    assert fifo(d,[0,1,2],1)[0]==6
    d['t']=np.zeros(3,dtype=np.int64)
    assert fifo(d,[0,1],1)[0]==0
    assert fifo(d,[0,1],1,allow_ties=True)[0]==6
    d=dict(t=np.asarray([0,NS,2*NS]),q=np.asarray([10,8,6]),p=np.asarray([100,100,100]),
           buyer=np.asarray([2,3,1]),seller=np.asarray([1,2,3]))
    assert triangles(d,[0,1,2],[1,2,3],2)==[(0,1,2,6)]
    assert not triangles(d,[0,1,2],[1,2,3],1)
    d['t']=np.zeros(3,dtype=np.int64)
    assert not triangles(d,[0,1,2],[1,2,3],2)
    assert triangles(d,[0,1,2],[1,2,3],2,allow_ties=True)==[(0,1,2,6)]


def main():
    synthetic_checks()
    d,digest=load()
    source=json.loads((ROOT/'outputs/summary.json').read_text())
    assert digest==source['source_sha256']
    assert len(d['t'])==source['valid_rows']
    assert Decimal(int(d['q'].sum()))/Q_SCALE==Decimal(source['total_base_volume'])
    assert Decimal(int((d['q']*d['p']).sum()))/QUOTE_SCALE==Decimal(source['total_quote_notional'])
    account_rows=read('account_features.csv')
    pair_rows=read('pair_features.csv')
    assert len(account_rows)==source['accounts']
    assert len(pair_rows)==source['account_pairs_including_self']
    assert sum(int(r['executions']) for r in pair_rows)==len(d['t'])
    assert sum(Decimal(r['notional_quote']) for r in pair_rows)==Decimal(source['total_quote_notional'])
    assert sum(Decimal(r['gross_base']) for r in account_rows)==2*Decimal(source['total_base_volume'])
    for r in pair_rows:
        for horizon in [1,10,60,300,3600,86400]:
            assert 0<=float(r[f'matched_leg_share_{horizon}s'])<=1

    selected={int(r['source_row']):r for r in read('priority_executions.csv')}
    with (ROOT/'data/raw/xms-challenge-data.csv').open(encoding='utf-8-sig',newline='') as f:
        for row_number,r in enumerate(csv.DictReader(f),2):
            if row_number not in selected:
                continue
            evidence=selected[row_number]
            assert np.datetime64(evidence['timestamp'],'ns')==np.datetime64(r['time_exchange'],'ns')
            assert evidence['maker_account_id']==r['user_maker_id']
            assert evidence['taker_account_id']==r['user_taker_id']
            assert evidence['taker_side']==r['taker_side']
            assert Decimal(evidence['quantity_base'])==Decimal(r['base_amount'])
            assert Decimal(evidence['price_quote_per_base'])==Decimal(r['price'])
            assert Decimal(evidence['notional_quote'])==Decimal(r['base_amount'])*Decimal(r['price'])
    allocated=Counter()
    bilateral=read('bilateral_allocations.csv')
    for r in bilateral:
        a,b=int(r['first_source_row'])-2,int(r['second_source_row'])-2
        q=int(Decimal(r['matched_base_one_leg'])*Q_SCALE)
        assert d['buyer'][a]==d['seller'][b] and d['seller'][a]==d['buyer'][b]
        assert 0<int(d['t'][b])-int(d['t'][a])<=3600*NS
        assert Decimal(r['matched_both_leg_quote'])==Decimal(q*(int(d['p'][a])+int(d['p'][b])))/QUOTE_SCALE
        allocated[a]+=q;allocated[b]+=q
    assert all(v<=int(d['q'][i]) for i,v in allocated.items())
    by_scenario=defaultdict(Counter)
    cycles=read('triangle_allocations.csv')
    for r in cycles:
        ids=[int(r[k])-2 for k in ['first_source_row','second_source_row','third_source_row']]
        a,b,c=ids
        q=int(Decimal(r['matched_base_each_leg'])*Q_SCALE)
        assert len(set(ids))==3
        assert d['buyer'][a]==d['seller'][b] and d['buyer'][b]==d['seller'][c] and d['buyer'][c]==d['seller'][a]
        if r['scenario']=='all_ties_permitted':
            assert d['t'][a]<=d['t'][b]<=d['t'][c]
        else:
            assert d['t'][a]<d['t'][b]<d['t'][c]
        assert int(d['t'][c])-int(d['t'][a])<=int(r['horizon_seconds'])*NS
        assert Decimal(r['matched_three_leg_quote'])==Decimal(q*sum(int(d['p'][i]) for i in ids))/QUOTE_SCALE
        counter=by_scenario[r['group_id'],r['scenario'],r['horizon_seconds']]
        for i in ids:
            counter[i]+=q
    assert all(v<=int(d['q'][i]) for counter in by_scenario.values() for i,v in counter.items())
    verdict=dict(status='PASS',source_sha256=digest,verified_priority_source_rows=len(selected),
                 verified_bilateral_allocations=len(bilateral),verified_triangle_allocations=len(cycles),
                 checks=['source and aggregate exact decimal reconciliation','partial-fill and horizon synthetic cases',
                         'timestamp-tie strict versus permitted synthetic cases','primary evidence references against raw CSV',
                         'opposite bilateral directions and strict chronology','three-cycle directions and chronology',
                         'no allocated fill quantity exceeds source capacity within a method/scenario/horizon',
                         'all emitted monetary allocations recomputed exactly'],
                 limit='Computational correctness checks do not validate the fraud hypotheses or conditional null model')
    (OUT/'verification.json').write_text(json.dumps(verdict,indent=2),encoding='utf-8')
    print(json.dumps(verdict,indent=2))


if __name__=='__main__':
    main()
