"""Conditional pairing reference, group chronology, conservative triangle allocations and pair controls."""
import csv
import json
from collections import Counter, defaultdict, deque
from itertools import combinations

import numpy as np

from investigate import OUT, ROOT, NS, Q_SCALE, P_SCALE, QUOTE_SCALE, SEED, amount, load, ratio, stamp, write, fifo


def read(name):
    with (OUT / name).open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def reference_model(d, bin_seconds=300):
    # Randomly permute maker labels conditional on 5-minute bin, taker side and quantity decade.
    # Expected counts preserve maker/taker account counts in each stratum. They do not model book priority.
    time_bin = (d['t'] - d['origin']) // (bin_seconds * NS)
    size_bin = np.searchsorted(np.asarray([1,10,100,1000,10000,100000,1000000], dtype=np.int64)*Q_SCALE, d['q'], side='right')
    assert size_bin.max() < 10
    _, strata = np.unique(time_bin*100 + d['side']*10 + size_bin, return_inverse=True)
    totals = np.bincount(strata)
    n = len(totals)
    roles = []
    for role in ['maker', 'taker']:
        keys, counts = np.unique(d[role]*n + strata, return_counts=True)
        by_account = defaultdict(dict)
        for key, count in zip(keys, counts):
            by_account[int(key)//n][int(key)%n] = int(count)
        roles.append(by_account)
    return strata, totals, roles


def expected_pair(a, b, totals, roles):
    makers, takers = roles
    expected = 0.0
    for m, t in [(a,b),(b,a)]:
        left, right = makers[m], takers[t]
        if len(left) > len(right):
            left, right = right, left
        for s, count in left.items():
            other = right.get(s,0)
            if other:
                expected += count*other/totals[s]
    return expected


def group_reference(members, d, strata, totals, rng, draws=999):
    m = np.bincount(strata, weights=np.isin(d['maker'], members), minlength=len(totals)).astype(np.int64)
    t = np.bincount(strata, weights=np.isin(d['taker'], members), minlength=len(totals)).astype(np.int64)
    use = (m > 0) & (t > 0)
    n, mg, tg = totals[use], m[use], t[use]
    samples = []
    for start in range(0, draws, 64):
        width = min(64, draws-start)
        values = rng.hypergeometric(mg[:,None], (n-mg)[:,None], tg[:,None], size=(len(n),width))
        samples.extend(values.sum(axis=0).tolist())
    return dict(expected_internal_executions=float(np.sum(mg*tg/n)),
                reference_p50_executions=float(np.quantile(samples,.5)),
                reference_p95_executions=float(np.quantile(samples,.95)),
                reference_p99_executions=float(np.quantile(samples,.99)),
                reference_max_executions=int(max(samples)), reference_draws=draws)


def triangles(d, indices, members, horizon, allow_ties=False):
    """Online greedy capacity allocation to seller->buyer three-cycles; each quantity used at most once."""
    queues = defaultdict(deque)
    result = []
    tolerance = horizon * NS
    for raw_i in indices:
        i = int(raw_i)
        c, a, t = int(d['seller'][i]), int(d['buyer'][i]), int(d['t'][i])
        remaining = int(d['q'][i])
        for b in members:
            if b in [a,c] or not remaining:
                continue
            first_queue, second_queue = queues[a,b], queues[b,c]
            for queue in [first_queue, second_queue]:
                while queue and (t-int(d['t'][queue[0][0]]) > tolerance or queue[0][1] == 0):
                    queue.popleft()
            while remaining and first_queue and second_queue:
                while first_queue and first_queue[0][1] == 0:
                    first_queue.popleft()
                if not first_queue:
                    break
                first = first_queue[0]
                first_t = int(d['t'][first[0]])
                second = None
                for candidate in second_queue:
                    second_t = int(d['t'][candidate[0]])
                    chronological = first_t <= second_t <= t if allow_ties else first_t < second_t < t
                    if candidate[1] and chronological:
                        second = candidate
                        break
                if second is None:
                    break
                q = min(remaining, first[1], second[1])
                first[1] -= q
                second[1] -= q
                remaining -= q
                result.append((first[0], second[0], i, q))
        if remaining:
            queues[c,a].append([i,remaining])
    # Validate disjoint volume accounting independent of queue logic.
    allocated = Counter()
    for a,b,c,q in result:
        for i in [a,b,c]:
            allocated[i] += q
    assert all(v <= int(d['q'][i]) for i,v in allocated.items())
    return result


def grouped_analysis(d, components, accounts, model):
    strata, totals, roles = model
    group_rows, member_rows, cycle_rows, day_rows, sync_rows = [], [], [], [], []
    rng = np.random.default_rng(SEED)
    for number, members in enumerate(components, 1):
        group_id = f'G{number:02}'
        internal_mask = np.isin(d['buyer'], members) & np.isin(d['seller'], members)
        idx = np.flatnonzero(internal_mask)
        total_q = int(d['q'][idx].sum())
        total_quote = int((d['q'][idx]*d['p'][idx]).sum())
        member_q = sum(int(round(float(accounts[m]['gross_base'])*Q_SCALE)) for m in members)
        base_net = []
        for user in members:
            buys = int(d['q'][idx][d['buyer'][idx] == user].sum())
            sells = int(d['q'][idx][d['seller'][idx] == user].sum())
            gross = buys+sells
            base_net.append(abs(buys-sells))
            member_rows.append(dict(group_id=group_id, account_id=user, internal_buy_base=amount(buys),
                internal_sell_base=amount(sells), internal_net_base=amount(buys-sells),
                internal_abs_net_to_gross=ratio(abs(buys-sells),gross),
                internal_share_of_account_base=ratio(gross,round(float(accounts[user]['gross_base'])*Q_SCALE)),
                all_activity_net_base=accounts[user]['net_base'], all_activity_abs_net_to_gross=accounts[user]['abs_net_to_gross'],
                maker_share=accounts[user]['maker_share'],
                max_abs_all_activity_relative_position_base=accounts[user]['max_abs_relative_position_base']))
        reference = group_reference(members,d,strata,totals,rng)
        row = dict(group_id=group_id, members='|'.join(map(str,members)), accounts=len(members),
                   internal_executions=len(idx), internal_quantity_base=amount(total_q),
                   internal_notional_quote=amount(total_quote,QUOTE_SCALE),
                   internal_fraction_of_member_gross_base=ratio(2*total_q,member_q),
                   sum_abs_member_internal_net_over_gross=ratio(sum(base_net),2*total_q),
                   first_internal_timestamp=stamp(d,idx[0]),last_internal_timestamp=stamp(d,idx[-1]),
                   **reference)
        row['observed_to_conditional_expected_executions']=ratio(len(idx),reference['expected_internal_executions'])
        for day in range(7):
            daily_idx=idx[((d['t'][idx]-d['origin'])//(86400*NS)) == day]
            day_rows.append(dict(group_id=group_id,date=f'2026-09-{21+day:02}',executions=len(daily_idx),
                                 quantity_base=amount(d['q'][daily_idx].sum()),
                                 notional_quote=amount((d['q'][daily_idx]*d['p'][daily_idx]).sum(),QUOTE_SCALE)))
        seen, unique = set(), []
        for i in idx:
            fingerprint=tuple(int(d[f][i]) for f in ['t','q','p','maker','taker','side'])
            if fingerprint not in seen:
                seen.add(fingerprint)
                unique.append(i)
        scenarios=[('all_strict',idx,False,h) for h in (60,300,3600)]
        scenarios.extend([('dedup_strict',unique,False,300),('all_ties_permitted',idx,True,300)])
        for scenario, indices, ties, horizon in scenarios:
            allocations=triangles(d,indices,members,horizon,ties)
            q=sum(3*q for _,_,_,q in allocations)
            quote=sum(q*(int(d['p'][a])+int(d['p'][b])+int(d['p'][c])) for a,b,c,q in allocations)
            row[f'triangle_leg_share_{scenario}_{horizon}s']=ratio(q,sum(int(d['q'][i]) for i in indices))
            row[f'triangle_quote_{scenario}_{horizon}s']=amount(quote,QUOTE_SCALE)
            for a,b,c,q in allocations:
                cycle_rows.append(dict(group_id=group_id, scenario=scenario,horizon_seconds=horizon,
                    first_source_row=a+2,second_source_row=b+2,third_source_row=c+2,
                    first_timestamp=stamp(d,a),second_timestamp=stamp(d,b),third_timestamp=stamp(d,c),
                    cycle_accounts=f"{int(d['seller'][a])}|{int(d['buyer'][a])}|{int(d['buyer'][b])}",
                    matched_base_each_leg=amount(q), matched_three_leg_quote=amount(q*(int(d['p'][a])+int(d['p'][b])+int(d['p'][c])),QUOTE_SCALE),
                    elapsed_seconds=amount(int(d['t'][c])-int(d['t'][a]),NS)))
        # Cross-account synchronization uses only taker actions against accounts OUTSIDE this whole group.
        external_times={}
        for user in members:
            ext=(d['taker']==user)&(~internal_mask)
            external_times[user]=np.unique((d['t'][ext]-d['origin'])//NS)
        for a,b in combinations(members,2):
            at,bt=external_times[a],external_times[b]
            common=len(np.intersect1d(at,bt))
            ac,bc=Counter((at//300).tolist()),Counter((bt//300).tolist())
            expected=sum(n*bc.get(k,0)/300 for k,n in ac.items())
            sync_rows.append(dict(group_id=group_id,account_a=a,account_b=b,external_taker_active_seconds_a=len(at),
                external_taker_active_seconds_b=len(bt),overlapping_seconds=common,
                uniform_within_5min_expected_overlap=expected, overlap_lift=ratio(common,expected),
                overlap_cosine=ratio(common,np.sqrt(len(at)*len(bt)))))
        group_rows.append(row)
        print(f'{group_id} {len(members)} accounts: {len(idx):,} internal fills; conditional lift {row["observed_to_conditional_expected_executions"]:.2f}',flush=True)
    write('group_features.csv',group_rows)
    write('group_members.csv',member_rows)
    write('group_daily.csv',day_rows)
    write('external_taker_synchrony.csv',sync_rows)
    cycle_columns=['group_id','scenario','horizon_seconds','first_source_row','second_source_row','third_source_row',
                   'first_timestamp','second_timestamp','third_timestamp','cycle_accounts','matched_base_each_leg',
                   'matched_three_leg_quote','elapsed_seconds']
    write('triangle_allocations.csv',cycle_rows,cycle_columns)
    return group_rows


def pairing_reference(pairs, model):
    _,totals,roles=model
    rows=[]
    for p in pairs:
        a,b=int(p['account_a']),int(p['account_b'])
        expected=expected_pair(a,b,totals,roles)
        rows.append(dict(account_a=a,account_b=b,observed_executions=int(p['executions']),
                         conditional_expected_executions=expected,
                         observed_to_conditional_expected_executions=ratio(int(p['executions']),expected)))
    write('pair_conditional_reference.csv',rows)


def direction_surrogates(d, leads, draws=999):
    """Shuffle direction within exact-quantity x day x maker-direction cells for each pair.

    This preserves daily directional base totals and maker-direction activity. Singleton cells have no freedom.
    It is an exploratory conditional surrogate, not a matching-engine simulation or a calibrated fraud p-value.
    """
    rng=np.random.default_rng(SEED)
    rows=[]
    account_rows={int(r['account_id']):r for r in read('account_features.csv')}
    all_pairs=read('pair_features.csv')
    for lead in leads:
        a,b=int(lead['account_a']),int(lead['account_b'])
        idx=np.flatnonzero(((d['buyer']==a)&(d['seller']==b))|((d['buyer']==b)&(d['seller']==a)))
        signs=(d['buyer'][idx]>d['seller'][idx]).astype(np.int8)
        cells=defaultdict(list)
        for k,i in enumerate(idx):
            # Preserve maker identity marginally but allow relation between direction and event time to vary.
            cells[(int((d['t'][i]-d['origin'])//(86400*NS)),int(d['q'][i]),int(d['maker'][i]))].append(k)
        movable=[np.asarray(v,dtype=np.int64) for v in cells.values() if len(v)>1 and len(np.unique(signs[v]))>1]
        q=int(d['q'][idx].sum())
        observed_q,_,_=fifo(d,idx,300)
        sample=[]
        for _ in range(draws):
            perm=signs.copy()
            for cell in movable:
                perm[cell]=rng.permutation(signs[cell])
            matched,_,_=fifo(d,idx,300,signs=perm)
            sample.append(ratio(2*matched,q))
        # Peer reference preserves approximate pair frequency, fill size and maker share of the endpoint roles.
        target_count=int(lead['executions'])
        target_size=float(lead['quantity_base'])/target_count
        target_makers=sorted([float(account_rows[a]['maker_share']),float(account_rows[b]['maker_share'])])
        peers=[]
        for p in all_pairs:
            if {int(p['account_a']),int(p['account_b'])}&{a,b}:
                continue
            count=int(p['executions'])
            size=float(p['quantity_base'])/count
            roles=sorted([float(account_rows[int(p['account_a'])]['maker_share']),float(account_rows[int(p['account_b'])]['maker_share'])])
            if count>=10 and .5<=count/target_count<=2 and .5<=size/target_size<=2 and max(abs(x-y) for x,y in zip(roles,target_makers))<=.2:
                peers.append(float(p['matched_leg_share_300s']))
        rows.append(dict(account_a=a,account_b=b,observed_300s_matched_leg_share=ratio(2*observed_q,q),
            surrogate_draws=draws,movable_cells=len(movable),movable_fills=sum(len(c) for c in movable),
            surrogate_p50=float(np.quantile(sample,.5)),surrogate_p95=float(np.quantile(sample,.95)),
            surrogate_p99=float(np.quantile(sample,.99)),surrogate_max=float(max(sample)),
            surrogate_draws_at_least_observed=int(np.count_nonzero(np.asarray(sample)>=ratio(2*observed_q,q))),
            peer_count=len(peers),peer_p50=float(np.quantile(peers,.5)) if peers else '',
            peer_p95=float(np.quantile(peers,.95)) if peers else '',
            peer_fraction_at_least_observed=float(np.mean(np.asarray(peers)>=ratio(2*observed_q,q))) if peers else '',
            inference_limit='Post-selection exploratory references; no calibrated probability of wash trading'))
    write('pair_direction_and_peer_controls.csv',rows)


def main():
    print('Loading exact amount cache',flush=True)
    d,_=load()
    summary=json.loads((OUT/'analysis_summary.json').read_text())
    accounts={int(r['account_id']):r for r in read('account_features.csv')}
    print('Building time-side-size conditional pairing reference',flush=True)
    model=reference_model(d)
    pairs=read('pair_features.csv')
    leads=read('pair_leads.csv')
    # Pair reference is calculated for the whole observed universe to avoid only presenting attractive examples.
    pairing_reference(pairs,model)
    grouped_analysis(d,summary['components'],accounts,model)
    print('Computing direction surrogates and frequency/size/role-matched peer references',flush=True)
    direction_surrogates(d,leads)
    print('Group and reference analysis complete',flush=True)


if __name__=='__main__':
    main()
