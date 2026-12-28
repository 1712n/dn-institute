"""Independent amount/source checks and synthetic checks for the extended investigation."""
import json
from collections import defaultdict
from decimal import Decimal

import numpy as np

from investigate import NS,Q_SCALE,QUOTE_SCALE,amount,load
from extended_common import EXT,read,packets,packet_rows,by_user,iso
from extended_coordination import covariance,match_events,shifted_flow
from extended_compensation import offset_stat


def main():
    test=np.asarray([[1,0,-2,3],[1,4,0,3],[-1,0,2,-3]],dtype=float)
    score,co=covariance(test);dot=test@test.T;norm=np.sqrt(np.diag(dot))
    assert np.allclose(score,dot/(norm[:,None]*norm[None,:]))
    assert np.array_equal(co,(test!=0).astype(int)@(test!=0).T.astype(int))
    rng=np.random.default_rng(7);flow=rng.integers(-5,6,size=(3,120)).astype(float)
    shifted,_=shifted_flow(flow,rng)
    assert np.array_equal(flow.reshape(3,2,60).sum(axis=2),shifted.reshape(3,2,60).sum(axis=2))
    assert np.array_equal(np.sort(flow.reshape(3,2,60),axis=2),np.sort(shifted.reshape(3,2,60),axis=2))
    assert offset_stat(np.asarray([[10,-10],[-10,10]]))==1
    assert offset_stat(np.asarray([[10,-10],[5,-5]]))==0
    fake=dict(t=np.asarray([0,2*NS,10*NS,12*NS]),q=np.asarray([100,100,200,200]),side=np.asarray([1,0,0,1]))
    assert len(match_events(fake,np.asarray([0,2]),np.asarray([1,3]),'opposite'))==2
    assert not match_events(fake,np.asarray([0,2]),np.asarray([1,3]),'same',tolerance=None)

    d,digest=load();p=packets(d);users=by_user(p)
    assert len(p['t'])==311376
    assert np.array_equal(np.sort(p['source_order']),np.arange(len(d['t'])))
    assert int(p['q'].sum())==int(d['q'].sum())
    assert int(p['quote'].sum())==int((d['q']*d['p']).sum())
    relationships={r['relationship_id']:r for r in read('outputs/extended/coordination_relationships.csv')}
    evidence=read('outputs/extended/coordination_evidence.csv')
    by_relation=defaultdict(list)
    for r in evidence:
        packet=int(r['packet_id']);refs=packet_rows(p,packet)
        assert r['source_rows']=='|'.join(str(int(i)+2) for i in refs)
        assert r['timestamp']==iso(p['t'][packet])
        assert Decimal(r['quantity_base'])==Decimal(int(d['q'][refs].sum()))/Q_SCALE
        user=int(p['user'][packet])
        assert np.all(d['taker'][refs]==user)
        assert np.all(d['t'][refs]==p['t'][packet])
        assert np.all(d['side'][refs]==p['side'][packet])
        by_relation[r['relationship_id']].append(r)
    matches=0
    for key,records in by_relation.items():
        r=relationships[key];used=set()
        a,b=int(r['account_a']),int(r['account_b'])
        assert not np.any(((d['buyer']==a)&(d['seller']==b))|((d['buyer']==b)&(d['seller']==a)))
        for left,right in zip(records[::2],records[1::2]):
            li,ri=int(left['packet_id']),int(right['packet_id'])
            assert li not in used and ri not in used
            used.update([li,ri]);matches+=1
            assert 0<int(p['t'][ri])-int(p['t'][li])<=5*NS
            assert int(p['user'][li])==int(r['leader_account'])
            assert int(p['user'][ri])==int(r['follower_account'])
            if r['pattern']=='opposite_near_size_following':
                assert p['side'][li]!=p['side'][ri]
                assert abs(int(p['q'][li])-int(p['q'][ri]))/max(int(p['q'][li]),int(p['q'][ri]))<=.005
            else:assert p['side'][li]==p['side'][ri]
        assert len(records)//2==int(r['isolated_matches'])
    for r in read('outputs/extended/compensation_groups.csv'):
        ids=list(map(int,r['members'].split('|')))
        b=np.isin(d['buyer'],ids);s=np.isin(d['seller'],ids)
        net=int(d['q'][b].sum()-d['q'][s].sum())
        assert Decimal(r['all_activity_observed_net_base'])==Decimal(net)/Q_SCALE
        external=b^s
        assert net==int(d['q'][external&b].sum()-d['q'][external&s].sum())
    episodes={r['episode_id']:r for r in read('outputs/extended/bot_episodes.csv')}
    grouped=defaultdict(list)
    for r in read('outputs/extended/bot_episode_evidence.csv'):
        grouped[r['episode_id']].append(int(r['packet_id']))
    for key,ids in grouped.items():
        e=episodes[key]
        assert len(ids)==int(e['bundles']) and len(set(ids))==len(ids)
        assert np.all(np.diff(p['t'][ids])>0)
        assert np.all(np.diff(p['t'][ids])<=int(e['maximum_gap_seconds'])*NS)
        assert np.mean(np.diff(p['side'][ids])!=0)>=.8
        assert Decimal(e['observed_episode_net_base'])==Decimal(int(np.where(p['side'][ids],p['q'][ids],-p['q'][ids]).sum()))/Q_SCALE
    null=read('outputs/extended/global_flow_full_scan_null.csv')
    assert len(null)==39
    assert all(0<=float(r['maximum_absolute_cosine'])<=1 for r in null)
    reference=json.loads((EXT/'compensation_summary.json').read_text())['pooled_reference']
    if reference['successful_draws']==0:
        assert reference['status']=='insufficient_distinct_matched_peers' and reference['draws_exactly_zero'] is None
    result=dict(status='PASS',source_sha256=digest,taker_bundles_verified=len(p['t']),
        relationship_matches_verified=matches,unit_clip_scenario_episodes_verified=len(episodes),
        checks=['every source fill belongs to exactly one taker/time/side bundle','bundle quantities and quote reconcile exactly',
                'sparse flow cosine and overlap match independent dense calculation','hour shifts preserve per-account hourly totals and value multisets',
                'isolated-match synthetic sign and chronology tests','all relationship evidence points to source fills with correct direction and sizes',
                'no packet reuse inside a matched relationship','no direct executions for detected behavioral relationships',
                'all pooled nets equal external-only nets','unit-clip episode chronology and net reconcile',
                'insufficient peer reference is not represented as a zero probability'],
        limitation='Computational correctness does not establish bots, common owners, true balances, synthetic data or wash intent')
    (EXT/'verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
