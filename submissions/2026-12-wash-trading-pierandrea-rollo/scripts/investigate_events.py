"""Timestamp ambiguity diagnostics and detailed chronology for the preselected 58-8240 lead."""
import csv
import json
from collections import Counter

import numpy as np

from investigate import OUT, NS, Q_SCALE, QUOTE_SCALE, amount, load, ratio, stamp, write


def main():
    d,_=load()
    n=int(max(d['buyer'].max(),d['seller'].max()))+1
    times,time_id=np.unique(d['t'],return_inverse=True)
    keys=np.concatenate([time_id*n+d['buyer'],time_id*n+d['seller']])
    quantity=np.tile(d['q'],2)
    sign=np.repeat([1,-1],len(d['t']))
    order=np.argsort(keys,kind='stable')
    first=np.r_[0,np.flatnonzero(np.diff(keys[order]))+1]
    unique=keys[order[first]]
    buys=np.add.reduceat(np.where(sign[order]>0,quantity[order],0),first)
    sells=np.add.reduceat(np.where(sign[order]<0,quantity[order],0),first)
    counts=np.diff(np.r_[first,len(keys)])
    rows=[]
    for pos in np.flatnonzero((buys>0)&(sells>0)):
        user=int(unique[pos]%n)
        t=int(times[unique[pos]//n])
        rows.append(dict(account_id=user,timestamp=str(np.datetime64(t,'ns')),executions=int(counts[pos]),
            buy_base=amount(buys[pos]),sell_base=amount(sells[pos]),net_base=amount(buys[pos]-sells[pos]),
            exact_offset=int(buys[pos]==sells[pos]),
            interpretation='Mixed buy/sell timestamp bundle; event ordering unobserved'))
    rows.sort(key=lambda r:r['executions'],reverse=True)
    write('simultaneous_offsets.csv',rows)
    with (OUT/'account_features.csv').open(encoding='utf-8',newline='') as f:
        accounts=list(csv.DictReader(f))
    isolated=[r for r in accounts if int(r['unique_timestamps'])==1 and int(r['executions'])>=20 and float(r['buy_base'])>0 and float(r['sell_base'])>0]
    write('single_timestamp_accounts.csv',isolated,list(accounts[0]))
    isolated_ids=[int(r['account_id']) for r in isolated]
    selected=np.flatnonzero(np.isin(d['buyer'],isolated_ids)|np.isin(d['seller'],isolated_ids))
    write('single_timestamp_account_executions.csv',(
        dict(source_row=int(i)+2,timestamp=stamp(d,i),buyer=int(d['buyer'][i]),seller=int(d['seller'][i]),
             quantity_base=amount(d['q'][i]),price_quote_per_base=amount(d['p'][i],10000)) for i in selected),
        ['source_row','timestamp','buyer','seller','quantity_base','price_quote_per_base'])

    pair=np.flatnonzero(((d['buyer']==58)&(d['seller']==8240))|((d['buyer']==8240)&(d['seller']==58)))
    phase_seconds=((d['t'][pair]-d['origin'])%(300*NS))/NS
    sizes=Counter(d['q'][pair].tolist())
    pair_summary=dict(executions=len(pair),unique_timestamps=len(np.unique(d['t'][pair])),
        within_10_seconds_of_5minute_boundary=int(np.count_nonzero(np.minimum(phase_seconds,300-phase_seconds)<=10)),
        median_gap_seconds=float(np.median(np.diff(d['t'][pair])/NS)),
        gap_5th_percentile_seconds=float(np.quantile(np.diff(d['t'][pair])/NS,.05)),
        gap_95th_percentile_seconds=float(np.quantile(np.diff(d['t'][pair])/NS,.95)),
        most_frequent_quantity_base=amount(sizes.most_common(1)[0][0]),
        most_frequent_quantity_executions=sizes.most_common(1)[0][1],
        first_source_row=int(pair[0])+2,last_source_row=int(pair[-1])+2,
        phase_note='Period 300 seconds chosen after exploratory inspection; descriptive concentration, not a calibrated periodicity p-value')
    # Inventory paths include all counterparties and aggregate timestamp ties before cumulating.
    paths=[]
    pair_set=set(pair.tolist())
    for user in [58,8240]:
        indices=np.flatnonzero((d['buyer']==user)|(d['seller']==user))
        balance=0
        for i in indices:
            delta=int(d['q'][i])*(1 if d['buyer'][i]==user else -1)
            balance+=delta
            paths.append(dict(account_id=user,source_row=int(i)+2,timestamp=stamp(d,i),
                              time_hours=float((d['t'][i]-d['origin'])/NS/3600),
                              signed_base=amount(delta),cumulative_relative_base=amount(balance),
                              is_internal_pair=int(i in pair_set)))
    write('pair_58_8240_all_activity.csv',paths)
    summary=dict(mixed_side_timestamp_bundles=len(rows),
        mixed_side_accounts=len({r['account_id'] for r in rows}),
        exactly_offset_timestamp_bundles=sum(r['exact_offset'] for r in rows),
        single_timestamp_accounts_20_plus=len(isolated),pair_58_8240=pair_summary)
    (OUT/'event_diagnostics.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    main()
