"""Population-wide signed-flow scan and isolated taker-bundle matching with temporal controls.

No known account IDs are used in discovery. Directly trading pairs are excluded from this scan.
"""
import json
from itertools import combinations

import numpy as np

from investigate import ROOT,NS,SEED,Q_SCALE,amount,load
from extended_common import EXT,write,packets,packet_rows,by_user,iso


def covariance(flow):
    """Sparse exact dot-product accumulation, avoiding a dense time x account cross-product."""
    n=flow.shape[0]
    cross=np.zeros((n,n),dtype=float);overlap=np.zeros((n,n),dtype=np.int32)
    time,user=np.nonzero(flow.T)
    splits=np.r_[0,np.flatnonzero(np.diff(time))+1,len(time)]
    for start,stop in zip(splits[:-1],splits[1:]):
        ids=user[start:stop];v=flow[ids,time[start]]
        ix=np.ix_(ids,ids)
        cross[ix]+=v[:,None]*v[None,:]
        overlap[ix]+=1
    norm=np.sqrt(np.maximum(0,np.diag(cross)))
    denominator=norm[:,None]*norm[None,:]
    score=np.divide(cross,denominator,out=np.zeros_like(cross),where=denominator>0)
    return np.clip(score,-1,1),overlap


def shifted_flow(flow,rng):
    users=flow.shape[0];hours=flow.shape[1]//60
    hourly=flow.reshape(users,hours,60)
    shift=rng.integers(0,60,size=(users,hours,1))
    positions=(np.arange(60)[None,None,:]-shift)%60
    return np.take_along_axis(hourly,positions,axis=2).reshape(flow.shape),shift[:,:,0]


def match_events(p,left,right,direction,lag_seconds=5,tolerance=.005,right_times=None):
    lt=p['t'][left];rt=p['t'][right] if right_times is None else right_times
    order=np.argsort(rt,kind='stable');right=right[order];rt=rt[order]
    window=int(lag_seconds*NS);matched=[];used_left=set();used_right=set()
    for j,t in enumerate(rt):
        lo=np.searchsorted(lt,t-window,side='left');hi=np.searchsorted(lt,t,side='left')
        if hi-lo!=1:continue
        li=int(left[lo]);ri=int(right[j]);lead_t=int(lt[lo])
        if np.searchsorted(rt,lead_t+window,side='right')-np.searchsorted(rt,lead_t,side='right')!=1:continue
        if li in used_left or ri in used_right:continue
        same=p['side'][li]==p['side'][ri]
        if (direction=='same')!=same:continue
        gap=abs(int(p['q'][li])-int(p['q'][ri]))/max(int(p['q'][li]),int(p['q'][ri]))
        if tolerance is not None and gap>tolerance:continue
        used_left.add(li);used_right.add(ri)
        matched.append((li,ri,int(t)-lead_t,gap))
    return matched


def shift_times(times,origin,rng):
    relative=times-origin;hour=relative//(3600*NS)
    offsets=rng.integers(37,1801,size=168)*NS
    return origin+hour*(3600*NS)+(relative%(3600*NS)+offsets[hour])%(3600*NS)


def main():
    EXT.mkdir(parents=True,exist_ok=True)
    d,digest=load();p=packets(d);users=by_user(p)
    eligible=sorted(u for u,idx in users.items() if len(idx)>=20)
    lookup={u:i for i,u in enumerate(eligible)}
    flow=np.zeros((len(eligible),7*24*60),dtype=float)
    count_flow=np.zeros_like(flow)
    for user in eligible:
        idx=users[user];minute=(p['t'][idx]-d['origin'])//(60*NS)
        np.add.at(flow[lookup[user]],minute,np.where(p['side'][idx]>0,p['q'][idx],-p['q'][idx]))
        np.add.at(count_flow[lookup[user]],minute,np.where(p['side'][idx]>0,1,-1))
    direct=np.zeros((len(eligible),len(eligible)),dtype=bool)
    for a,b in zip(d['buyer'],d['seller']):
        ai,bi=lookup.get(int(a)),lookup.get(int(b))
        if ai is not None and bi is not None:direct[ai,bi]=direct[bi,ai]=True
    excluded=direct|np.eye(len(eligible),dtype=bool)
    print(f'Global scan: {len(eligible)} accounts with >=20 taker bundles',flush=True)
    quantity_score,quantity_overlap=covariance(flow)
    count_score,count_overlap=covariance(count_flow)
    quantity_usable=np.where(quantity_overlap>=20,quantity_score,0)
    count_usable=np.where(count_overlap>=20,count_score,0)
    use_count=np.abs(count_usable)>np.abs(quantity_usable)
    score=np.where(use_count,count_usable,quantity_usable)
    overlap=np.where(use_count,count_overlap,quantity_overlap)
    allowed=(~excluded)&(overlap>=20)
    ix=np.transpose(np.nonzero(np.triu(allowed&(np.abs(score)>=.7),k=1)))
    candidate_rows=[]
    for a,b in ix:
        candidate_rows.append(dict(account_a=eligible[a],account_b=eligible[b],signed_minute_flow_cosine=float(score[a,b]),
                                   quantity_flow_cosine=float(quantity_score[a,b]),bundle_count_flow_cosine=float(count_score[a,b]),
                                   discovery_view='bundle_count' if use_count[a,b] else 'base_quantity',
                                   coactive_nonzero_minutes=int(overlap[a,b]),direct_executions=0))
    candidate_rows.sort(key=lambda r:abs(r['signed_minute_flow_cosine']),reverse=True)
    write('global_flow_candidates.csv',candidate_rows,['account_a','account_b','signed_minute_flow_cosine','quantity_flow_cosine','bundle_count_flow_cosine','discovery_view','coactive_nonzero_minutes','direct_executions'])
    rng=np.random.default_rng(SEED)
    null=[]
    for run in range(39):
        shuffled,offsets=shifted_flow(flow,rng)
        qv,qo=covariance(shuffled)
        count_hour=count_flow.reshape(len(eligible),168,60)
        shuffled_count=np.take_along_axis(count_hour,(np.arange(60)[None,None,:]-offsets[:,:,None])%60,axis=2).reshape(count_flow.shape)
        cv,co=covariance(shuffled_count)
        qv=np.where(qo>=20,qv,0);cv=np.where(co>=20,cv,0)
        choose=np.abs(cv)>np.abs(qv)
        values=np.where(choose,cv,qv);coactive=np.where(choose,co,qo)
        keep=(~excluded)&(coactive>=20)
        maxima=float(np.max(np.abs(values[keep]))) if keep.any() else 0.0
        passing=int(np.count_nonzero(np.triu(keep&(np.abs(values)>=.7),k=1)))
        # Reconstruct the same account/hour minute shifts on the original bundles and rerun candidate matching.
        null_p=dict(p);null_p['t']=p['t'].copy();null_users={}
        for user in eligible:
            indices=users[user];relative=p['t'][indices]-d['origin'];hour=relative//(3600*NS)
            null_p['t'][indices]=d['origin']+hour*(3600*NS)+(relative%(3600*NS)+offsets[lookup[user],hour]*60*NS)%(3600*NS)
            null_users[user]=indices[np.argsort(null_p['t'][indices],kind='stable')]
        temporal_max={'same':0,'opposite':0};qualified=0
        for ai,bi in np.transpose(np.nonzero(np.triu(keep&(np.abs(values)>=.7),k=1))):
            a,b=eligible[ai],eligible[bi];direction='same' if values[ai,bi]>0 else 'opposite'
            tol=None if direction=='same' else .005
            ab=match_events(null_p,null_users[a],null_users[b],direction,tolerance=tol)
            ba=match_events(null_p,null_users[b],null_users[a],direction,tolerance=tol)
            selected,follower=(ab,b) if len(ab)>=len(ba) else (ba,a)
            temporal_max[direction]=max(temporal_max[direction],len(selected))
            if len(selected)>=10 and len(selected)/len(users[follower])>=(.5 if direction=='same' else .15):qualified+=1
        null.append(dict(run=run+1,maximum_absolute_cosine=maxima,pairs_above_0_7=passing,
                         maximum_same_side_isolated_matches=temporal_max['same'],
                         maximum_opposite_size_isolated_matches=temporal_max['opposite'],
                         temporal_pairs_passing_minimum_support=qualified))
        if (run+1)%10==0:print(f'Full population surrogate scan {run+1}/39',flush=True)
    write('global_flow_full_scan_null.csv',null)
    global_max=max(r['maximum_absolute_cosine'] for r in null)
    global_temporal_max={'same':max(r['maximum_same_side_isolated_matches'] for r in null),
                         'opposite':max(r['maximum_opposite_size_isolated_matches'] for r in null)}
    relationships=[];evidence=[];sensitivity=[]
    for number,c in enumerate(candidate_rows,1):
        a,b=c['account_a'],c['account_b'];direction='same' if c['signed_minute_flow_cosine']>0 else 'opposite'
        tolerance=None if direction=='same' else .005
        forward=match_events(p,users[a],users[b],direction,tolerance=tolerance)
        backward=match_events(p,users[b],users[a],direction,tolerance=tolerance)
        leader,follower,matches=(a,b,forward) if len(forward)>=len(backward) else (b,a,backward)
        controls=[]
        for run in range(99):
            shifted=shift_times(p['t'][users[follower]],int(d['origin']),rng)
            m=match_events(p,users[leader],users[follower],direction,tolerance=tolerance,right_times=shifted)
            controls.append(len(m))
        coverage=len(matches)/len(users[follower])
        required=.5 if direction=='same' else .15
        temporal_pass=len(matches)>=10 and coverage>=required and len(matches)>3*max(controls,default=0)
        group_id=f'C{number:03}'
        row=dict(c,relationship_id=group_id,pattern='same_side_following' if direction=='same' else 'opposite_near_size_following',
            leader_account=leader,follower_account=follower,leader_bundles=len(users[leader]),follower_bundles=len(users[follower]),
            isolated_matches=len(matches),follower_coverage=coverage,
            median_lag_seconds=float(np.median([v[2]/NS for v in matches])) if matches else '',
            median_quantity_gap=float(np.median([v[3] for v in matches])) if matches else '',
            time_shift_draws=99,time_shift_max_matches=max(controls),time_shift_median_matches=float(np.median(controls)),
            exceeds_full_scan_reference=int(abs(c['signed_minute_flow_cosine'])>global_max),
            full_scan_temporal_max_matches=global_temporal_max[direction],
            exceeds_full_scan_temporal_reference=int(len(matches)>global_temporal_max[direction]),
            temporal_confirmation=int(temporal_pass),
            matches_first_three_days=sum(int(p['t'][li]-d['origin'])<3*86400*NS for li,_,_,_ in matches),
            matches_last_four_days=sum(int(p['t'][li]-d['origin'])>=3*86400*NS for li,_,_,_ in matches),
            interpretation='Shared execution pattern; common signal, hedging, shared software or feed construction remain alternatives; not wash trading by itself')
        relationships.append(row)
        if temporal_pass:
            for li,ri,lag,gap in matches:
                for role,packet_id in [('leader',li),('follower',ri)]:
                    refs=packet_rows(p,packet_id)
                    evidence.append(dict(relationship_id=group_id,leader_account=leader,follower_account=follower,
                        role=role,packet_id=packet_id,timestamp=iso(p['t'][packet_id]),
                        taker_side='BUY' if p['side'][packet_id] else 'SELL',quantity_base=amount(p['q'][packet_id]),
                        lag_seconds=lag/NS,quantity_gap=gap,
                        source_rows='|'.join(str(int(i)+2) for i in refs)))
            for window in [1,3,5,10]:
                for tol in ([None] if direction=='same' else [0,.0025,.005,.01]):
                    n=len(match_events(p,users[leader],users[follower],direction,window,tol))
                    sensitivity.append(dict(relationship_id=group_id,lag_window_seconds=window,
                                            max_quantity_gap='' if tol is None else tol,isolated_matches=n))
        if number%20==0:print(f'Temporal confirmation {number}/{len(candidate_rows)}',flush=True)
    if relationships:write('coordination_relationships.csv',relationships)
    else:write('coordination_relationships.csv',[],['relationship_id','temporal_confirmation'])
    write('coordination_evidence.csv',evidence,['relationship_id','leader_account','follower_account','role','packet_id','timestamp','taker_side','quantity_base','lag_seconds','quantity_gap','source_rows'])
    write('coordination_sensitivity.csv',sensitivity,['relationship_id','lag_window_seconds','max_quantity_gap','isolated_matches'])
    selected=[r for r in relationships if r['temporal_confirmation']]
    summary=dict(source_sha256=digest,eligible_accounts=len(eligible),all_unordered_pairs=len(eligible)*(len(eligible)-1)//2,
        no_direct_pairs_with_20_coactive_minutes=int(np.count_nonzero(np.triu(allowed,k=1))),
        flow_candidates=len(candidate_rows),population_surrogate_runs=39,maximum_null_absolute_cosine=global_max,
        maximum_null_same_side_matches=global_temporal_max['same'],maximum_null_opposite_size_matches=global_temporal_max['opposite'],
        temporal_confirmed_relationships=len(selected),confirmed_same_side=sum(r['pattern']=='same_side_following' for r in selected),
        confirmed_opposite=sum(r['pattern']=='opposite_near_size_following' for r in selected),
        global_null_definition='Rerun both signed-minute-flow views (base quantity and bundle count), all pairs and isolated temporal candidate matching after identical account/hour shifts; same eligibility and direct-pair exclusion. Does not simulate orders or calibrate every method/window of the investigation.',
        temporal_null_definition='Shift the selected follower independently within each clock hour; fixed selected orientation, conditional exploratory contrast, not a fraud probability',
        selected_relationships=[{k:r[k] for k in ['relationship_id','leader_account','follower_account','pattern','isolated_matches','median_lag_seconds','signed_minute_flow_cosine']} for r in selected])
    (EXT/'coordination_summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps(summary,indent=2))


if __name__=='__main__':main()
