"""Detect sustained unit-clip oscillation episodes; automation-compatible, not wash labels."""
import json
from collections import Counter

import numpy as np

from investigate import NS,Q_SCALE,QUOTE_SCALE,amount,load
from extended_common import EXT,write,packets,packet_rows,by_user,iso


def segments(p,indices,gap_seconds):
    result=[];current=[]
    for raw in indices:
        i=int(raw);unit=5<=p['q'][i]<=15
        continuous=current and 0<int(p['t'][i])-int(p['t'][current[-1]])<=gap_seconds*NS
        if not unit or (current and not continuous):
            if len(current)>=50:result.append(current)
            current=[]
        if unit:current.append(i)
    if len(current)>=50:result.append(current)
    return result


def main():
    d,digest=load();p=packets(d);rows=[];evidence=[]
    for user,indices in by_user(p).items():
        if len(indices)<50:continue
        for gap_seconds,idx in [(g,s) for g in [5,15,30] for s in segments(p,indices,g)]:
            sides=p['side'][idx];switch=float(np.mean(np.diff(sides)!=0))
            if switch<.8 or p['t'][idx[-1]]-p['t'][idx[0]]<5*NS:continue
            episode_id=f'B{len(rows)+1:03}'
            net=int(np.where(sides,p['q'][idx],-p['q'][idx]).sum())
            cash=int(np.where(sides,-p['quote'][idx],p['quote'][idx]).sum())
            rows.append(dict(episode_id=episode_id,account_id=user,maximum_gap_seconds=gap_seconds,bundles=len(idx),
                first_timestamp=iso(p['t'][idx[0]]),last_timestamp=iso(p['t'][idx[-1]]),
                duration_seconds=float((p['t'][idx[-1]]-p['t'][idx[0]])/NS),direction_switch_share=switch,
                quantity_min_base=amount(min(p['q'][idx])),quantity_max_base=amount(max(p['q'][idx])),
                modal_quantity_base=amount(Counter(p['q'][idx].tolist()).most_common(1)[0][0]),
                observed_episode_net_base=amount(net),observed_episode_cash_quote=amount(cash,QUOTE_SCALE),
                interpretation='Unit-clip alternation / execution-loop behavior; common control and artificial-volume intent not established'))
            for i in idx:
                evidence.append(dict(episode_id=episode_id,account_id=user,packet_id=i,timestamp=iso(p['t'][i]),
                    side='BUY' if p['side'][i] else 'SELL',quantity_base=amount(p['q'][i]),
                    source_rows='|'.join(str(int(k)+2) for k in packet_rows(p,i))))
    write('bot_episodes.csv',rows,['episode_id','account_id','maximum_gap_seconds','bundles','first_timestamp','last_timestamp','duration_seconds',
        'direction_switch_share','quantity_min_base','quantity_max_base','modal_quantity_base','observed_episode_net_base',
        'observed_episode_cash_quote','interpretation'])
    write('bot_episode_evidence.csv',evidence,['episode_id','account_id','packet_id','timestamp','side','quantity_base','source_rows'])
    summary=dict(source_sha256=digest,unit_clip_episodes=len(rows),accounts=sorted({r['account_id'] for r in rows}),
                 scope='All taker accounts; >=50 bundles, 0.5-1.5 base per bundle, positive gap limits 5/15/30s, >=80% direction switches. Episodes repeat across gap scenarios; do not sum them. Exploratory fixed-size band, not a universal wash detector.')
    (EXT/'bot_episode_summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps(summary,indent=2));print(rows)


if __name__=='__main__':main()
