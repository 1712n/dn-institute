"""Post-review checks inspired by public submissions; implemented independently on our source.

This is NOT part of the frozen pre-review investigation. See provenance in the emitted JSON.
No peer code is imported or run. These tests do not establish data construction or misconduct.
"""
import csv
import json
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

import numpy as np

from investigate import ROOT, Q_SCALE, P_SCALE, QUOTE_SCALE, NS, amount, load, stamp

DEST=ROOT/'outputs/benchmark'


def write(name,rows):
    with (DEST/name).open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader();w.writerows(rows)


def anchor_screen(d):
    # A witness has identical timestamp/price/taker side but BOTH a different maker and taker.
    # Quantity is deliberately NOT constrained. This is not an exact-duplicate detector.
    buckets=defaultdict(list)
    for i in range(len(d['t'])):
        buckets[int(d['t'][i]),int(d['p'][i]),int(d['side'][i])].append(i)
    anchored=np.zeros(len(d['t']),dtype=bool)
    for indices in buckets.values():
        if len(indices)<2:
            continue
        pairs={(int(d['maker'][i]),int(d['taker'][i])) for i in indices}
        maker_count=Counter(a for a,b in pairs)
        taker_count=Counter(b for a,b in pairs)
        for i in indices:
            m,t=int(d['maker'][i]),int(d['taker'][i])
            anchored[i]=len(pairs)-maker_count[m]-taker_count[t]+1>0
    n=int(max(d['buyer'].max(),d['seller'].max()))+1
    _,time_id=np.unique(d['t'],return_inverse=True)
    keys=np.concatenate([time_id*n*4+d['maker']*4+d['side']*2,
                         time_id*n*4+d['taker']*4+d['side']*2+1])
    hits=np.tile(anchored,2)
    order=np.argsort(keys,kind='stable')
    starts=np.r_[0,np.flatnonzero(np.diff(keys[order]))+1]
    unique=keys[order[starts]]
    hit=np.maximum.reduceat(hits[order],starts)
    user=(unique%(n*4))//4
    role=unique%2
    count=np.bincount(user*2+role,minlength=n*2).reshape(n,2)
    hit_count=np.bincount(user*2+role,weights=hit,minlength=n*2).reshape(n,2).astype(int)
    rows=[]
    for a in np.flatnonzero((count[:,0]>=20)&(count[:,1]>=20)):
        rates=hit_count[a]/count[a]
        rows.append(dict(account_id=int(a),maker_groups=int(count[a,0]),taker_groups=int(count[a,1]),
                         maker_groups_with_witness=int(hit_count[a,0]),taker_groups_with_witness=int(hit_count[a,1]),
                         maker_rate=float(rates[0]),taker_rate=float(rates[1]),minimum_role_rate=float(min(rates))))
    rows.sort(key=lambda r:r['minimum_role_rate'],reverse=True)
    write('provenance_account_screen.csv',rows)
    selected=[r['account_id'] for r in rows if r['minimum_role_rate']>=.9]
    selected_set=set(selected)
    evidence=[]
    selected_idx=np.flatnonzero(np.isin(d['maker'],selected)|np.isin(d['taker'],selected))
    outside_hits={}
    for raw_i in selected_idx:
        i=int(raw_i)
        witnesses=[]
        key=int(d['t'][i]),int(d['p'][i]),int(d['side'][i])
        for j in buckets[key]:
            if (int(d['maker'][j]) not in selected_set and int(d['taker'][j]) not in selected_set
                and d['maker'][j]!=d['maker'][i] and d['taker'][j]!=d['taker'][i]):
                witnesses.append(j)
        witness=witnesses[0] if witnesses else None
        outside_hits[i]=bool(witnesses)
        evidence.append(dict(source_row=i+2,timestamp=stamp(d,i),maker=int(d['maker'][i]),taker=int(d['taker'][i]),
                             quantity_base=amount(d['q'][i]),price=amount(d['p'][i],P_SCALE),
                             taker_side='BUY' if d['side'][i] else 'SELL',
                             outside_witness_source_row=witness+2 if witness is not None else '',
                             witness_quantity_base=amount(d['q'][witness]) if witness is not None else '',
                             witness_maker=int(d['maker'][witness]) if witness is not None else '',
                             witness_taker=int(d['taker'][witness]) if witness is not None else '',
                             witness_quantity_matches=int(any(d['q'][j]==d['q'][i] for j in witnesses))))
    write('provenance_row_witnesses.csv',evidence)
    group_hits=[]
    for a in selected:
        for role_name in ['maker','taker']:
            groups=defaultdict(list)
            for i in np.flatnonzero(d[role_name]==a):
                groups[int(d['t'][i]),int(d['side'][i])].append(int(i))
            hits=sum(any(outside_hits.get(i,False) for i in indices) for indices in groups.values())
            group_hits.append(dict(account_id=a,role=role_name,groups=len(groups),groups_with_outside_witness=hits))
    write('provenance_outside_group_checks.csv',group_hits)
    pair=np.flatnonzero(((d['buyer']==58)&(d['seller']==8240))|((d['buyer']==8240)&(d['seller']==58)))
    return dict(eligible_accounts=len(rows),selected_accounts=selected,
                minimum_rate_outside_selected=max((r['minimum_role_rate'] for r in rows if r['account_id'] not in selected_set),default=0),
                selected_account_rows=len(selected_idx),rows_with_outside_witness=sum(outside_hits.values()),
                direct_pair_rows=len(pair),direct_pair_rows_with_outside_witness=sum(outside_hits.get(int(i),False) for i in pair),
                direct_pair_rows_with_equal_quantity_witness=sum(r['witness_quantity_matches'] for r in evidence if r['maker'] in [58,8240] and r['taker'] in [58,8240]),
                all_selected_role_groups_have_outside_witness=all(r['groups']==r['groups_with_outside_witness'] for r in group_hits),
                interpretation='Systematic event coincidence, not proof of copying, synthetic generation, common control or wash trading; quantities need not match')


def ledgers(d):
    with (ROOT/'outputs/investigation/group_features.csv').open(encoding='utf-8',newline='') as f:
        groups=[r for r in csv.DictReader(f) if r['group_id'] in ['G02','G04']]
    fingerprints=np.column_stack([d[f] for f in ['t','q','p','maker','taker','side']])
    _,unique=np.unique(fingerprints,axis=0,return_index=True)
    full_mask=np.zeros(len(d['t']),dtype=bool);full_mask[unique]=True
    rows=[]
    for group in groups:
        ids=list(map(int,group['members'].split('|')))
        for scenario,keep in [('all',np.ones(len(d['t']),dtype=bool)),('one_per_identical_tuple',full_mask)]:
            buy=np.isin(d['buyer'],ids)&keep
            sell=np.isin(d['seller'],ids)&keep
            internal=buy&sell
            external=buy^sell
            net=int(d['q'][buy].sum()-d['q'][sell].sum())
            cash=int((d['q'][sell]*d['p'][sell]).sum()-(d['q'][buy]*d['p'][buy]).sum())
            maker_quote=int((d['q'][keep&np.isin(d['maker'],ids)]*d['p'][keep&np.isin(d['maker'],ids)]).sum())
            taker_quote=int((d['q'][keep&np.isin(d['taker'],ids)]*d['p'][keep&np.isin(d['taker'],ids)]).sum())
            idx=np.flatnonzero(external)
            signed=np.where(buy[idx],d['q'][idx],-d['q'][idx])
            _,starts=np.unique(d['t'][idx],return_index=True)
            path=np.cumsum(np.add.reduceat(signed,starts))
            row=dict(group_id=group['group_id'],scenario=scenario,internal_executions=int(internal.sum()),
                external_executions=int(external.sum()),pooled_net_base=amount(net),observed_quote_cashflow=amount(cash,QUOTE_SCALE),
                relative_marked_trading_result_quote=amount(cash+net*int(d['p'][-1]),QUOTE_SCALE),
                pooled_relative_position_min=amount(path.min()),pooled_relative_position_max=amount(path.max()),
                maker_leg_quote=amount(maker_quote,QUOTE_SCALE),taker_leg_quote=amount(taker_quote,QUOTE_SCALE),
                external_taker_share_by_execution_count=float(np.mean(np.isin(d['taker'][external],ids))),
                external_taker_share_by_quote=float((d['q'][external & np.isin(d['taker'],ids)]*d['p'][external & np.isin(d['taker'],ids)]).sum()/(d['q'][external]*d['p'][external]).sum()))
            # Illustrative fees only; venue fees and rewards are unknown.
            for maker_bps,taker_bps in [(0,2),(2,5),(-1,1)]:
                fee=(Decimal(maker_quote)*maker_bps+Decimal(taker_quote)*taker_bps)/(QUOTE_SCALE*10000)
                result=Decimal(cash+net*int(d['p'][-1]))/QUOTE_SCALE-fee
                row[f'result_maker_{maker_bps}_taker_{taker_bps}_bps_quote']=format(result,'f')
            rows.append(row)
    write('pooled_ledgers.csv',rows)
    return rows


def blocks_and_gaps(d):
    idx=np.flatnonzero(((d['buyer']==58)&(d['seller']==8240))|((d['buyer']==8240)&(d['seller']==58)))
    rows=[]
    for k in range(0,len(idx)-1,2):
        a,b=int(idx[k]),int(idx[k+1])
        rows.append(dict(first_source_row=a+2,second_source_row=b+2,quantity_base=amount(d['q'][a]),
                         same_quantity=int(d['q'][a]==d['q'][b]),opposite_direction=int(d['buyer'][a]==d['seller'][b]),
                         lag_seconds=amount(int(d['t'][b])-int(d['t'][a]),NS)))
    write('exact_disjoint_reversals.csv',rows)
    gaps=[]
    for j in np.flatnonzero(np.diff(d['t'])>10*60*NS):
        gaps.append(dict(before_source_row=int(j)+2,after_source_row=int(j)+3,
                         before_timestamp=stamp(d,int(j)),after_timestamp=stamp(d,int(j)+1),
                         gap_seconds=amount(int(d['t'][j+1])-int(d['t'][j]),NS),
                         explanation='Unobserved interval; cannot distinguish inactivity from missing data or interruption'))
    gaps.sort(key=lambda r:Decimal(r['gap_seconds']),reverse=True)
    write('tape_gaps.csv',gaps)
    return dict(disjoint_blocks=len(rows),exact_opposite_blocks=sum(r['same_quantity'] and r['opposite_direction'] for r in rows),
                median_reversal_seconds=float(np.median([float(r['lag_seconds']) for r in rows])),
                gaps_over_10_minutes=len(gaps),largest_gap=gaps[0])


def main():
    DEST.mkdir(parents=True,exist_ok=True)
    d,digest=load()
    anchor=anchor_screen(d)
    ledger=ledgers(d)
    blocks=blocks_and_gaps(d)
    summary=dict(stage='Post-review supplementary checks; explicitly distinct from frozen pre-review analysis',
        source_sha256=digest,provenance='Independent implementation; no peer code imported or executed',
        inspiration_sources=[
            'https://github.com/1712n/dn-institute/pull/1241',
            'https://github.com/1712n/dn-institute/pull/1246',
            'https://github.com/1712n/dn-institute/pull/1252'],
        anchor_screen=anchor,pooled_ledgers=ledger,exact_pair_reversals=blocks,
        interpretation='The priority patterns remain observed, but provenance verification should precede attribution to real traders; fee scenarios are illustrative, not known venue economics')
    (DEST/'followup_checks.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    main()
