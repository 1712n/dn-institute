"""External-flow compensation and matched signed-inventory cohorts. No balance/ownership inference."""
import json
from decimal import Decimal

import networkx as nx
import numpy as np

from investigate import NS,Q_SCALE,QUOTE_SCALE,SEED,amount,scaled,load
from extended_common import EXT,read,write


def offset_stat(flows):
    denominator=int(np.abs(flows).sum())
    return 1-int(np.abs(flows.sum(axis=0)).sum())/denominator if denominator else 0.0


def shift_offsets(flows,slots,rng,draws):
    n,hours=flows.shape[0],flows.shape[1]//slots
    view=flows.reshape(n,hours,slots);den=int(np.abs(flows).sum());samples=[]
    for _ in range(draws):
        offsets=rng.integers(0,slots,size=(n,hours,1))
        shifted=np.take_along_axis(view,(np.arange(slots)[None,None,:]-offsets)%slots,axis=2)
        samples.append(1-int(np.abs(shifted.sum(axis=0)).sum())/den if den else 0.0)
    return np.asarray(samples)


def main():
    d,digest=load();rng=np.random.default_rng(SEED)
    accounts={int(r['account_id']):r for r in read('outputs/investigation/account_features.csv')}
    primary=[r for r in read('outputs/investigation/group_features.csv') if r['group_id'] in ['G02','G04']]
    targets=[(r['group_id'],list(map(int,r['members'].split('|'))),'primary_review_group') for r in primary]
    relationships=read('outputs/extended/coordination_relationships.csv')
    graph=nx.Graph()
    for r in relationships:
        if r['temporal_confirmation']!='1':continue
        a,b=int(r['account_a']),int(r['account_b'])
        if r['pattern']=='opposite_near_size_following':targets.append(('M'+r['relationship_id'],[a,b],'opposite_flow_relation'))
        else:graph.add_edge(a,b)
    copies=sorted([sorted(c) for c in nx.connected_components(graph)],key=lambda c:(-len(c),c))
    for i,members in enumerate(copies,1):targets.append((f'COPY{i:02}',members,'same_side_following_component'))
    group_rows=[];flow_rows=[];member_rows=[];timing_rows=[]
    for group_id,members,kind in targets:
        inside_buy=np.isin(d['buyer'],members);inside_sell=np.isin(d['seller'],members)
        internal=inside_buy&inside_sell;external=inside_buy^inside_sell
        nets=[scaled(accounts[u]['net_base'],Q_SCALE) for u in members]
        abs_sum=sum(abs(v) for v in nets);net=sum(nets)
        row=dict(group_id=group_id,kind=kind,members='|'.join(map(str,members)),accounts=len(members),
            all_activity_observed_net_base=amount(net),sum_abs_individual_net_base=amount(abs_sum),
            endpoint_cancellation_share=(1-abs(net)/abs_sum) if abs_sum else '',
            individually_exact_zero_accounts=sum(v==0 for v in nets),
            zero_endpoint_adds_information=int(abs_sum>0 and net==0),
            internal_executions=int(internal.sum()),external_executions=int(external.sum()),
            internal_quote=amount((d['q'][internal]*d['p'][internal]).sum(),QUOTE_SCALE),
            interpretation='Period flow and conditional timing contrast; not actual balances, owners or proof of wash trading')
        for u in members:
            member_rows.append(dict(group_id=group_id,account_id=u,observed_net_base=accounts[u]['net_base'],
                gross_base=accounts[u]['gross_base'],maker_share=accounts[u]['maker_share'],
                max_abs_relative_position_base=accounts[u]['max_abs_relative_position_base']))
        for seconds in [60,300,900]:
            bins=7*86400//seconds;flows=np.zeros((len(members),bins),dtype=np.int64)
            for k,u in enumerate(members):
                b=external&(d['buyer']==u);s=external&(d['seller']==u)
                np.add.at(flows[k],(d['t'][b]-d['origin'])//(seconds*NS),d['q'][b])
                np.add.at(flows[k],(d['t'][s]-d['origin'])//(seconds*NS),-d['q'][s])
            observed=offset_stat(flows)
            draws=999 if group_id in ['G02','G04'] or kind=='opposite_flow_relation' else 199
            sample=shift_offsets(flows,3600//seconds,rng,draws)
            timing_rows.append(dict(group_id=group_id,bin_seconds=seconds,observed_offset_share=observed,
                surrogate_draws=draws,surrogate_p50=float(np.quantile(sample,.5)),surrogate_p95=float(np.quantile(sample,.95)),
                surrogate_p99=float(np.quantile(sample,.99)),surrogate_max=float(sample.max()),
                surrogate_draws_at_least_observed=int((sample>=observed-1e-14).sum()),
                null='Independently rotate each member external signed flow within clock hours; preserves hourly totals, not minute market shocks'))
            if seconds==300:
                for k,u in enumerate(members):
                    for time_bin in np.flatnonzero(flows[k]):
                        flow_rows.append(dict(group_id=group_id,account_id=u,bin_5minute=int(time_bin),signed_external_base=amount(flows[k,time_bin])))
        group_rows.append(row)
        print(f'{group_id}: {len(members)} accounts, pooled observed net {amount(net)} base',flush=True)
    write('compensation_groups.csv',group_rows)
    write('compensation_members.csv',member_rows)
    write('external_flow_offset_controls.csv',timing_rows)
    write('external_flows_5minute.csv',flow_rows)

    # Conditional signed endpoint reference for the non-flat members of G02.
    members=next(m for g,m,k in targets if g=='G02')
    pools={};pool_rows=[]
    for target in members:
        a=accounts[target];net=scaled(a['net_base'],Q_SCALE);gross=float(a['gross_base']);fills=int(a['executions']);maker=float(a['maker_share'])
        candidates=[]
        for u,b in accounts.items():
            if u in members:continue
            bn=scaled(b['net_base'],Q_SCALE)
            if not bn or (bn>0)!=(net>0):continue
            bg=float(b['gross_base']);bf=int(b['executions']);bm=float(b['maker_share'])
            if not(.5<=bg/gross<=2 and .5<=bf/fills<=2 and abs(bm-maker)<=.15 and .25<=abs(bn/net)<=4):continue
            distance=abs(np.log(bg/gross))+abs(np.log(bf/fills))+abs(bm-maker)*3+abs(np.log(abs(bn/net)))
            candidates.append((distance,u))
        pools[target]=[u for _,u in sorted(candidates)[:50]]
        pool_rows.extend(dict(target_account=target,peer_account=u,peer_observed_net_base=accounts[u]['net_base']) for u in pools[target])
    write('pooled_endpoint_peer_pools.csv',pool_rows,['target_account','peer_account','peer_observed_net_base'])
    reference=[];order=sorted(members,key=lambda u:len(pools[u]))
    matching_graph=nx.Graph();left=[('target',u) for u in order];matching_graph.add_nodes_from(left,bipartite=0)
    matching_graph.add_edges_from((('target',u),('peer',v)) for u in order for v in pools[u])
    matching=nx.algorithms.bipartite.maximum_matching(matching_graph,top_nodes=left)
    feasible=sum(node in matching for node in left)==len(members)
    if feasible:
        for run in range(20000):
            chosen=[]
            for target in order:
                available=[u for u in pools[target] if u not in chosen]
                if not available:break
                chosen.append(int(rng.choice(available)))
            if len(chosen)!=len(members):continue
            value=sum(scaled(accounts[u]['net_base'],Q_SCALE) for u in chosen)
            reference.append(dict(draw=run+1,members='|'.join(map(str,chosen)),pooled_observed_net_base=amount(value),absolute_net_base=amount(abs(value))))
    write('pooled_endpoint_peer_draws.csv',reference,['draw','members','pooled_observed_net_base','absolute_net_base'])
    values=[scaled(r['absolute_net_base'],Q_SCALE) for r in reference]
    stats=dict(source_sha256=digest,groups=len(targets),same_side_components=len(copies),
        pooled_reference=dict(target='G02',target_pooled_net_base='0',successful_draws=len(reference),
            minimum_peer_pool=min(map(len,pools.values())),maximum_peer_pool=max(map(len,pools.values())),
            status='available' if values else 'insufficient_distinct_matched_peers',
            draws_exactly_zero=sum(v==0 for v in values) if values else None,closest_absolute_net_base=amount(min(values)) if values else '',
            design='Preserve each target sign; peer calipers on turnover, fills, maker share and nonzero net magnitude; sequential draws without duplicate IDs',
            limit='Target selected after exploration; peer matching and exact endpoint cannot calibrate misconduct or true false-positive rates'),
        notes='External-only flow offset is separate from mechanically cancelling internal trades; individually flat accounts make pooled zero uninformative')
    (EXT/'compensation_summary.json').write_text(json.dumps(stats,indent=2),encoding='utf-8')
    print(json.dumps(stats,indent=2))


if __name__=='__main__':main()
