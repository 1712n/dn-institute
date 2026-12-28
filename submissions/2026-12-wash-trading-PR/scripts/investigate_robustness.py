"""Candidate graph sensitivity, chronological recurrence and conditional-reference sensitivity."""
import csv
import json
from itertools import product

import networkx as nx
import numpy as np

from investigate import OUT, NS, Q_SCALE, QUOTE_SCALE, load, amount, ratio, write
from investigate_groups import reference_model, read


def graph_components(pairs, share=.03, imbalance=.2, fills=10):
    graph=nx.Graph()
    for p in pairs:
        if int(p['executions'])>=fills and float(p['directional_imbalance'])<=imbalance and min(float(p['share_of_a_base']),float(p['share_of_b_base']))>=share:
            graph.add_edge(int(p['account_a']),int(p['account_b']))
    return [set(c) for c in nx.connected_components(graph)]


def best_overlap(target,components):
    best=max(components,key=lambda c:len(c&target)/len(c|target),default=set())
    if not best & target:
        best=set()
    return best,ratio(len(best&target),len(best|target))


def subset_data(d,keep):
    return {k:v[keep] if v.ndim else v for k,v in d.items()}


def recompute_graph_pairs(d):
    base=int(max(d['buyer'].max(),d['seller'].max()))+1
    gross=np.zeros(base,dtype=np.int64)
    np.add.at(gross,d['buyer'],d['q'])
    np.add.at(gross,d['seller'],d['q'])
    lo,hi=np.minimum(d['buyer'],d['seller']),np.maximum(d['buyer'],d['seller'])
    key=lo*base+hi
    order=np.argsort(key,kind='stable')
    starts=np.r_[0,np.flatnonzero(np.diff(key[order]))+1]
    count=np.diff(np.r_[starts,len(order)])
    quantity=np.add.reduceat(d['q'][order],starts)
    a_buys=np.add.reduceat(np.where(d['buyer'][order]==lo[order],d['q'][order],0),starts)
    a,b=lo[order[starts]],hi[order[starts]]
    return [dict(account_a=int(a[i]),account_b=int(b[i]),executions=int(count[i]),
                 directional_imbalance=ratio(abs(2*a_buys[i]-quantity[i]),quantity[i]),
                 share_of_a_base=ratio(quantity[i],gross[a[i]]),share_of_b_base=ratio(quantity[i],gross[b[i]])) for i in range(len(starts))]


def main():
    d,_=load()
    groups=read('group_features.csv')
    targets={r['group_id']:set(map(int,r['members'].split('|'))) for r in groups}
    pairs=read('pair_features.csv')
    rows=[]
    for share,imbalance,fills in product([.02,.03,.05],[.1,.2,.3],[10,20,30]):
        components=graph_components(pairs,share,imbalance,fills)
        for gid,target in targets.items():
            best,jaccard=best_overlap(target,components)
            rows.append(dict(group_id=gid,min_mutual_base_share=share,max_pair_imbalance=imbalance,min_pair_fills=fills,
                             recovered_members='|'.join(map(str,sorted(best))),membership_jaccard=jaccard))
    write('component_threshold_sensitivity.csv',rows)

    # Deduplication scenario is an alternative export interpretation, never an assertion of truth.
    fingerprint=np.column_stack([d[f] for f in ['t','q','p','maker','taker','side']])
    _,unique=np.unique(fingerprint,axis=0,return_index=True)
    unique=np.sort(unique)
    assert len(d['t'])-len(unique)==6696
    dedup=subset_data(d,unique)
    rows=[]
    for scenario,source in [('all',d),('dedup',dedup)]:
        for seconds in [60,300,3600]:
            print(f'Conditional sensitivity: {scenario}, {seconds}s strata',flush=True)
            strata,totals,_=reference_model(source,seconds)
            for gid,target in targets.items():
                members=list(target)
                maker=np.isin(source['maker'],members)
                taker=np.isin(source['taker'],members)
                m=np.bincount(strata,weights=maker,minlength=len(totals))
                t=np.bincount(strata,weights=taker,minlength=len(totals))
                expected=float(np.sum(m*t/totals))
                observed=int(np.count_nonzero(maker&taker))
                rows.append(dict(group_id=gid,scenario=scenario,bin_seconds=seconds,observed_internal_executions=observed,
                                 conditional_expected_executions=expected,observed_to_expected=ratio(observed,expected)))
    write('conditional_reference_sensitivity.csv',rows)

    train_keep=(d['t']-d['origin'])<3*86400*NS
    train_components=graph_components(recompute_graph_pairs(subset_data(d,np.flatnonzero(train_keep))))
    rows=[]
    for gid,target in targets.items():
        best,jaccard=best_overlap(target,train_components)
        for phase,keep in [('first_three_days',train_keep),('last_four_days',~train_keep)]:
            idx=np.flatnonzero(keep&np.isin(d['buyer'],list(target))&np.isin(d['seller'],list(target)))
            row=dict(group_id=gid,phase=phase,training_discovery_best_members='|'.join(map(str,sorted(best))),
                     training_membership_jaccard=jaccard,internal_executions=len(idx),
                     internal_notional_quote=amount((d['q'][idx]*d['p'][idx]).sum(),QUOTE_SCALE))
            residual=[]
            for user in target:
                residual.append(abs(int(d['q'][idx][d['buyer'][idx]==user].sum())-int(d['q'][idx][d['seller'][idx]==user].sum())))
            row['sum_abs_individual_net_over_internal_gross']=ratio(sum(residual),2*int(d['q'][idx].sum()))
            row['validation_limit']='Methods and targets already inspected on full week; temporal recurrence only, not an untouched holdout'
            rows.append(row)
    write('chronological_recurrence.csv',rows)
    print('Robustness analysis complete',flush=True)


if __name__=='__main__':
    main()
