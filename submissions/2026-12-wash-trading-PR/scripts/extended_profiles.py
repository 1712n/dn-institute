"""Bot-compatible execution features and interval/quantity controls for every observed account."""
import json
from collections import Counter,deque
from decimal import Decimal

import numpy as np

from investigate import NS,Q_SCALE,QUOTE_SCALE,amount,load
from extended_common import EXT,write,read,packets,by_user,iso


def roundtrip(p,idx,horizon=60):
    queues=[deque(),deque()];matched=0
    for raw in idx:
        i=int(raw);t=int(p['t'][i]);left=int(p['q'][i]);side=int(p['side'][i])
        opposite=queues[1-side]
        while opposite and t-int(p['t'][opposite[0][0]])>horizon*NS:
            opposite.popleft()
        while left and opposite:
            old,q=opposite[0]
            if p['t'][old]==t:
                break
            take=min(left,q);matched+=take;left-=take
            if take==q:opposite.popleft()
            else:opposite[0][1]-=take
        if left:queues[side].append([i,left])
    assert 2*matched<=int(p['q'][idx].sum())
    return 2*matched/int(p['q'][idx].sum())


def main():
    EXT.mkdir(parents=True,exist_ok=True)
    d,digest=load();p=packets(d);users=by_user(p)
    accounts={int(r['account_id']):r for r in read('outputs/investigation/account_features.csv')}
    rows=[];period_rows=[];packet_rows=[]
    periods=[1,5,10,30,60,300,600,3600]
    for user,a in accounts.items():
        idx=users.get(user,np.asarray([],dtype=int))
        count=len(idx)
        r=dict(account_id=user,all_execution_count=int(a['executions']),taker_bundles=count,
               unique_taker_timestamps=0,active_taker_days=0,active_5minute_bins=0,
               strict_direction_switch_share='',same_timestamp_adjacent_bundles=0,
               modal_bundle_base='',modal_quantity_share='',quantity_hhi='',
               small_0_5_to_1_5_base_share='',roundtrip_taker_base_share_60s='',
               median_positive_gap_seconds='',positive_gap_cv='',
               all_activity_observed_net_base=a['net_base'],all_activity_gross_base=a['gross_base'],
               all_activity_quote=a['notional_quote'],maker_execution_share=a['maker_share'],
               exact_zero_active_days=a['exact_zero_active_days'],active_days=a['active_days'],
               observation='Signed period flow, not actual account balance; taker bundles are not verified orders')
        if count:
            t=p['t'][idx];q=p['q'][idx];s=p['side'][idx];unique=np.unique(t)
            gaps=np.diff(t)
            values,time_counts=np.unique(t,return_counts=True)
            ambiguous=np.isin(t,values[time_counts>1])
            valid=(gaps>0)&(~ambiguous[:-1])&(~ambiguous[1:])
            quantity=Counter(q.tolist());modal,modal_count=quantity.most_common(1)[0]
            switches=(np.diff(s)!=0)&valid
            r.update(unique_taker_timestamps=len(unique),active_taker_days=len(np.unique((t-d['origin'])//(86400*NS))),
                active_5minute_bins=len(np.unique((t-d['origin'])//(300*NS))),
                strict_direction_switch_share=float(switches.sum()/valid.sum()) if valid.any() else '',
                same_timestamp_adjacent_bundles=int((gaps==0).sum()),
                modal_bundle_base=amount(modal),modal_quantity_share=modal_count/count,
                quantity_hhi=sum(v*v for v in quantity.values())/(count*count),
                small_0_5_to_1_5_base_share=float(np.mean((q>=5)&(q<=15))),
                roundtrip_taker_base_share_60s=roundtrip(p,idx),
                median_positive_gap_seconds=float(np.median(gaps[valid])/NS) if valid.any() else '',
                positive_gap_cv=float(np.std(gaps[valid])/np.mean(gaps[valid])) if valid.any() else '')
            for period in periods:
                phase=((unique-d['origin'])%(period*NS))/(period*NS)
                R=float(abs(np.exp(2j*np.pi*phase).mean()))
                support=(len(unique)>=30 and len(np.unique((unique-d['origin'])//(period*NS)))>=20
                         and int(unique[-1]-unique[0])>=20*period*NS and r['active_taker_days']>=2)
                period_rows.append(dict(account_id=user,period_seconds=period,unique_timestamps=len(unique),
                    phase_resultant=R,support_adequate=int(support),
                    interpretation='Exploratory periodicity; eight periods screened, no calibrated bot or fraud probability'))
            if count>=20:
                for k in idx:
                    packet_rows.append(dict(packet_id=int(k),account_id=user,timestamp=iso(p['t'][k]),
                        taker_side='BUY' if p['side'][k] else 'SELL',quantity_base=amount(p['q'][k]),
                        notional_quote=amount(p['quote'][k],QUOTE_SCALE),fills=int(p['fills'][k]),
                        first_source_row=int(p['first'][k])+2))
        rows.append(r)
    write('account_bot_features.csv',rows)
    write('account_periodicity.csv',period_rows)
    write('eligible_taker_bundles.csv',packet_rows)
    candidates=[]
    periodic={r['account_id']:r for r in sorted(period_rows,key=lambda x:x['phase_resultant']) if r['support_adequate'] and r['phase_resultant']>=.9}
    for r in rows:
        reasons=[]
        if r['account_id'] in periodic:reasons.append('supported_periodic_execution')
        if r['taker_bundles']>=50 and r['modal_quantity_share']>=.5:reasons.append('recurrent_taker_quantity')
        if r['taker_bundles']>=50 and r['strict_direction_switch_share']!='' and r['strict_direction_switch_share']>=.75 and r['roundtrip_taker_base_share_60s']>=.5:
            reasons.append('rapid_alternation_and_reversal')
        if reasons:
            candidates.append(dict(r,automation_indicators='|'.join(reasons),
                interpretation='Automation-compatible behavior, not proof of a bot or wash trading'))
    candidates.sort(key=lambda r:r['taker_bundles'],reverse=True)
    write('automation_leads.csv',candidates)
    summary=dict(source_sha256=digest,taker_bundles=len(p['t']),eligible_accounts_20_bundles=sum(len(v)>=20 for v in users.values()),
        all_accounts=len(accounts),automation_leads=len(candidates),
        zero_net_accounts=sum(Decimal(r['net_base'])==0 for r in accounts.values()),
        note='Taker timestamp-side bundles reduce fill fragmentation; actual order IDs, bots and owners remain unobserved')
    (EXT/'profile_summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps(summary,indent=2))
    print('Automation lead sample:',[(r['account_id'],r['taker_bundles'],r['automation_indicators']) for r in candidates[:25]])


if __name__=='__main__':main()
