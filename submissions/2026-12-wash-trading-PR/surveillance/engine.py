"""Dataset-independent screens using the investigation's pure matching functions.

No account IDs, asset quantities, fixed week, or challenge conclusions are used.
Candidate generation is exploratory; references are conditional, never fraud probabilities.
"""
import csv
import hashlib
import json
import math
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

import networkx as nx
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from investigate import fifo, NS
from investigate_groups import triangles, group_reference
from extended_common import packets, by_user, packet_rows
from extended_coordination import covariance, match_events

FIELDS={
 'time_exchange':['time_exchange','timestamp','time','executed_at','timestamp_exchange'],
 'price':['price','execution_price','price_quote_per_base'],
 'base_amount':['base_amount','quantity','amount','size','quantity_base'],
 'taker_side':['taker_side','side','aggressor_side'],
 'user_taker_id':['user_taker_id','taker_account_id','taker_id','taker'],
 'user_maker_id':['user_maker_id','maker_account_id','maker_id','maker']}
DEFAULTS=dict(min_pair_fills=20,max_imbalance=.2,min_reciprocal_share=.03,
             horizon_seconds=300,min_bundle_count=20,min_episode_bundles=50,
             episode_gap_seconds=15,min_alternation=.8,following_seconds=5,
             size_tolerance=.005,max_indirect_accounts=500,reference_draws=19,
             indirect=True,seed=20261227)
LIMITS=dict(max_rows=1_000_000,max_days=366,max_accounts=100_000,
            indirect_cells=6_000_000,indirect_candidates=500,triangle_group_size=25)

def number(v):
    return format(v,'f')

def exact(v,scale):
    v=int(v);sign='-' if v<0 else '';v=abs(v)
    whole,frac=divmod(v,scale)
    return sign+str(whole)+(('.'+str(frac).zfill(len(str(scale))-1).rstrip('0')) if frac else '')

def write_csv(path,rows,fields):
    """Escape spreadsheet formula prefixes in text exports; internal IDs stay unchanged."""
    with path.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader()
        for row in rows:
            w.writerow({k:("'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@'))
                          and (k in {'account','buyer','seller','maker','taker','account_a','account_b','leader','follower','title'}
                               or not re.fullmatch(r'-?\d+(\.\d+)?',v)) else v)
                        for k,v in row.items() if k in fields})

def reader(path):
    f=path.open(encoding='utf-8-sig',newline='')
    sample=f.read(16384);f.seek(0)
    try:dialect=csv.Sniffer().sniff(sample,delimiters=',;\t')
    except csv.Error:dialect=csv.excel
    r=csv.DictReader(f,dialect=dialect)
    if not r.fieldnames or len(set(r.fieldnames))!=len(r.fieldnames):
        f.close();raise ValueError('CSV needs a header with unique column names.')
    return f,r

def preview(path):
    f,r=reader(path)
    try:
        columns=r.fieldnames
        if len(columns)>100:raise ValueError('At most 100 columns are supported.')
        sample=[]
        for _,row in zip(range(5),r):sample.append({k:str(row.get(k,''))[:250] for k in columns})
        lookup={k.lower():k for k in columns}
        mapping={k:next((lookup[a] for a in aliases if a in lookup),'') for k,aliases in FIELDS.items()}
        pair=next((lookup[k] for k in ['symbol','pair','trading_pair','instrument'] if k in lookup),'')
        return dict(columns=columns,sample=sample,mapping=mapping,pair_column=pair,
                    required=list(FIELDS),bytes=path.stat().st_size)
    finally:f.close()

def configuration(raw):
    unknown=set(raw)-set(DEFAULTS)
    if unknown:raise ValueError('Unknown parameters: '+', '.join(sorted(unknown)))
    c={**DEFAULTS,**raw}
    for k,lo,hi in [('min_pair_fills',2,10000),('horizon_seconds',1,86400),
        ('min_bundle_count',10,10000),('min_episode_bundles',10,10000),
        ('episode_gap_seconds',1,3600),('following_seconds',1,60),
        ('max_indirect_accounts',2,1000),('reference_draws',9,199),('seed',0,2**32-1)]:
        if isinstance(c[k],bool) or not isinstance(c[k],(int,float)) or int(c[k])!=c[k] or not lo<=c[k]<=hi:
            raise ValueError(f'{k} must be an integer from {lo} to {hi}.')
        c[k]=int(c[k])
    for k,lo,hi in [('max_imbalance',0,1),('min_reciprocal_share',0,1),('min_alternation',.5,1),('size_tolerance',0,.5)]:
        if isinstance(c[k],bool) or not isinstance(c[k],(int,float)) or not math.isfinite(c[k]) or not lo<=c[k]<=hi:
            raise ValueError(f'{k} must be between {lo} and {hi}.')
    if not isinstance(c['indirect'],bool):raise ValueError('indirect must be true or false.')
    return c

def load(path,mapping,pair_column='',pair_value=''):
    f,r=reader(path)
    try:
        if set(mapping)!=set(FIELDS) or any(v not in r.fieldnames for v in mapping.values()):
            raise ValueError('Map all six required fields to columns in this file.')
        if len(set(mapping.values()))!=6:raise ValueError('Each required field needs a different column.')
        if pair_column and pair_column not in r.fieldnames:raise ValueError('Unknown pair column.')
        if not pair_column:
            pair_column=preview(path)['pair_column']
        records=[];invalid=[];excluded=0;symbols=set();tz_modes=set();raw_count=0;backward=0;last=None
        q_digits=p_digits=0;fingerprints=Counter()
        for source_row,raw in enumerate(r,2):
            raw_count+=1
            if raw_count>LIMITS['max_rows']:raise ValueError('The local workbench supports at most 1,000,000 rows per run.')
            if pair_column:
                symbol=raw.get(pair_column,'') or '';symbols.add(symbol)
                if pair_value and symbol!=pair_value:excluded+=1;continue
            try:
                if None in raw or any(raw.get(v) is None for v in mapping.values()):raise ValueError('Malformed CSV row')
                row={k:raw[v] for k,v in mapping.items()}
                if any(len(v)>512 for v in row.values()):raise ValueError('A required field exceeds 512 characters')
                timestamp=row['time_exchange'].strip()
                dt=datetime.fromisoformat(timestamp)
                aware=dt.utcoffset() is not None
                if aware:dt=dt.astimezone(timezone.utc).replace(tzinfo=None)
                if not 1678<=dt.year<=2261:raise ValueError('Timestamp outside supported 1678–2261 range')
                fraction=re.search(r'[T ]\d{2}:\d{2}:\d{2}[.,](\d+)',timestamp)
                digits=fraction.group(1) if fraction else ''
                if len(digits)>9 and any(x!='0' for x in digits[9:]):raise ValueError('Timestamp precision exceeds nanoseconds')
                extra_ns=int((digits+'000000000')[6:9])
                t=int(np.datetime64(dt.isoformat(),'ns').astype(np.int64))+extra_ns
                q=Decimal(row['base_amount'].strip());p=Decimal(row['price'].strip())
                for v in [q,p]:
                    if not v.is_finite() or v<=0:raise ValueError('Price and quantity must be finite and positive')
                    if len(v.as_tuple().digits)>30 or abs(v.as_tuple().exponent)>18:
                        raise ValueError('Amounts support up to 30 significant digits and 18 decimal places')
                side=row['taker_side'].strip().upper()
                if side not in ['BUY','SELL']:raise ValueError('Taker side must be BUY or SELL')
                taker=row['user_taker_id'];maker=row['user_maker_id']
                if not taker.strip() or not maker.strip():raise ValueError('Missing account ID')
                tz_modes.add(aware)
                backward+=int(last is not None and t<last);last=t
                q_digits=max(q_digits,max(0,-q.as_tuple().exponent));p_digits=max(p_digits,max(0,-p.as_tuple().exponent))
                key=tuple(row[k] for k in FIELDS);fingerprints[key]+=1
                records.append((t,q,p,taker,maker,int(side=='BUY'),source_row))
            except (ValueError,InvalidOperation,OverflowError) as e:
                invalid.append(dict(source_row=source_row,reason=str(e)))
        if pair_column and not pair_value and len(symbols)>1:
            raise ValueError('Multiple trading pairs found. Select a pair value before analysis; pairs cannot be pooled.')
        if len(tz_modes)>1:raise ValueError('Mixed timezone-aware and naive timestamps. Normalize the timezone explicitly before analysis.')
        if not records:raise ValueError('No valid executions remain after validation and pair selection.')
        # Integer conversion avoids Decimal-context rounding at high precision.
        def integer(v,digits):
            a=v.as_tuple();mantissa=int(''.join(map(str,a.digits)))
            return mantissa*10**(digits+a.exponent)
        qs,ps=10**q_digits,10**p_digits
        labels=sorted({x for row in records for x in row[3:5]});lookup={v:i for i,v in enumerate(labels)}
        if len(labels)>LIMITS['max_accounts']:raise ValueError('At most 100,000 accounts are supported.')
        records.sort(key=lambda x:x[0])
        d=dict(t=np.array([r[0] for r in records],dtype=np.int64),
               q=np.array([integer(r[1],q_digits) for r in records],dtype=object),
               p=np.array([integer(r[2],p_digits) for r in records],dtype=object),
               taker=np.array([lookup[r[3]] for r in records]),maker=np.array([lookup[r[4]] for r in records]),
               side=np.array([r[5] for r in records]),source=np.array([r[6] for r in records]))
        d['buyer']=np.where(d['side'],d['taker'],d['maker']);d['seller']=np.where(d['side'],d['maker'],d['taker'])
        d['origin']=np.asarray(int(d['t'][0])//(86400*NS)*(86400*NS))
        if int(d['t'][-1])-int(d['t'][0])>LIMITS['max_days']*86400*NS:
            raise ValueError('Select a time range no longer than 366 days.')
        info=dict(input_rows=raw_count,valid_rows=len(records),quarantined_rows=len(invalid),pair_filtered_rows=excluded,
          timezone='UTC (converted from explicit offsets)' if True in tz_modes else 'Unspecified (naive source timestamps)',
          out_of_order_transitions=backward,identical_occurrences_beyond_first=sum(n-1 for n in fingerprints.values()),
          pair_value=pair_value or (next(iter(symbols)) if len(symbols)==1 else 'Not supplied; one pair assumed'),
          quantity_scale=qs,price_scale=ps,first_timestamp=str(np.datetime64(int(d['t'][0]),'ns')),
          last_timestamp=str(np.datetime64(int(d['t'][-1]),'ns')),account_count=len(labels))
        return d,labels,info,invalid
    finally:f.close()

def analyze(path,out,mapping,raw_config,pair_column='',pair_value='',progress=lambda *a:None):
    out.mkdir(parents=True,exist_ok=True);c=configuration(raw_config);rng=np.random.default_rng(c['seed'])
    progress('Validate',8,'Validate rows, preserve source references and infer exact decimal scales.')
    d,labels,quality,invalid=load(path,mapping,pair_column,pair_value)
    qs,ps=quality['quantity_scale'],quality['price_scale'];n=len(labels);count=len(d['t'])
    amount=lambda v:exact(v,qs)
    quote=lambda v:exact(v,qs*ps)
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    def record(i):
        return dict(source_row=int(d['source'][i]),timestamp=str(np.datetime64(int(d['t'][i]),'ns')),
          buyer=labels[int(d['buyer'][i])],seller=labels[int(d['seller'][i])],
          maker=labels[int(d['maker'][i])],taker=labels[int(d['taker'][i])],
          taker_side='BUY' if d['side'][i] else 'SELL',quantity_base=amount(d['q'][i]),
          price_quote_per_base=exact(d['p'][i],ps),notional_quote=quote(d['q'][i]*d['p'][i]))
    write_csv(out/'normalized.csv',(record(i) for i in range(count)),list(record(0)))
    write_csv(out/'quarantine.csv',invalid,['source_row','reason'])
    accounts=[dict(id=label,fills=0,maker_fills=0,buy=0,sell=0,quote=0,partners=set()) for label in labels]
    pairs=defaultdict(list);self_rows=[]
    for i in range(count):
        b,s=int(d['buyer'][i]),int(d['seller'][i]);q=int(d['q'][i]);v=q*int(d['p'][i])
        accounts[b]['buy']+=q;accounts[s]['sell']+=q
        for u,other in [(b,s),(s,b)] if b!=s else [(b,s)]:
            a=accounts[u];a['fills']+=1;a['maker_fills']+=int(d['maker'][i]==u);a['quote']+=v;a['partners'].add(other)
        if b==s:self_rows.append(i)
        else:pairs[min(b,s),max(b,s)].append(i)
    findings=[];evidence=[];pair_rows=[];graph=nx.Graph();coverage={};warnings=[]
    def add(kind,title,members,observed,why,alternative,next_step,indices,metrics=None):
        fid=f'F{len(findings)+1:04}'
        item=dict(id=fid,detector=kind,title=title,accounts=[labels[int(u)] for u in members],
            observed=observed,interpretation=why,alternative=alternative,next_step=next_step,
            metrics=metrics or {},evidence_count=len(indices),preview=[record(int(i)) for i in indices[:30]])
        findings.append(item)
        for i in indices:evidence.append(dict(finding_id=fid,**record(int(i))))
        return item
    if invalid:warnings.append(f'{len(invalid)} invalid rows were quarantined, not silently included. Inspect quarantine.csv.')
    if quality['identical_occurrences_beyond_first']:warnings.append('Identical rows are retained. Duplicate semantics need execution IDs.')
    if self_rows:
        add('Self-match','Same-ID executions',sorted(set(d['buyer'][self_rows])),
            f'{len(self_rows)} executions have the same maker and taker ID.',
            'A direct same-ID match is observable; the business meaning still needs venue context.',
            'Account aggregation, internal crossing or reporting conventions may explain the IDs.',
            'Inspect execution IDs and self-trade prevention rules.',self_rows)
    progress('Direct relationships',23,'Profile every pair; run capacity-constrained matching for supported pairs.')
    windows=sorted({60,c['horizon_seconds'],3600});sensitivity=[];allocation_rows=[]
    for (a,b),values in pairs.items():
        idx=np.array(values);total=int(sum(d['q'][idx]));abuy=int(sum(d['q'][idx][d['buyer'][idx]==a]));bbuy=total-abuy
        gross_a=accounts[a]['buy']+accounts[a]['sell'];gross_b=accounts[b]['buy']+accounts[b]['sell']
        imbalance=abs(abuy-bbuy)/total;share=min(total/gross_a,total/gross_b)
        supported=len(idx)>=c['min_pair_fills'];matched={};alloc=[]
        if supported:
            for window in windows:
                used,_,chunks=fifo(d,idx,window,retain=window==c['horizon_seconds'])
                matched[str(window)]=2*used/total
                sensitivity.append(dict(account_a=labels[a],account_b=labels[b],window_seconds=window,matched_leg_share=2*used/total))
                if window==c['horizon_seconds']:alloc=chunks
        row=dict(account_a=labels[a],account_b=labels[b],fills=len(idx),base=amount(total),quote=quote(sum(d['q'][idx]*d['p'][idx])),
                 imbalance=imbalance,min_reciprocal_share=share,matching_tested=supported,matched_share=matched.get(str(c['horizon_seconds'])))
        pair_rows.append(row)
        if supported and imbalance<=c['max_imbalance'] and share>=c['min_reciprocal_share']:graph.add_edge(a,b)
        if supported and (imbalance<=c['max_imbalance'] and share>=c['min_reciprocal_share'] or matched[str(c['horizon_seconds'])]>=.5):
            item=add('Reciprocity',f'{labels[a]} ↔ {labels[b]}',[a,b],
              f'{len(idx)} direct fills; {matched[str(c["horizon_seconds"])]:.1%} of base volume matched within {c["horizon_seconds"]} seconds.',
              'Reciprocal activity is compatible with coordinated turnover, but also ordinary short-term trading.',
              'Market making, fragmented orders and independent inventory rebalancing can create reversals.',
              'Review source rows, longer and shorter matching windows, ownership and order instructions.',idx.tolist(),
              dict(imbalance=imbalance,min_reciprocal_share=share,matching=matched))
            for x,y,q,lag in alloc:allocation_rows.append(dict(finding_id=item['id'],first_source_row=int(d['source'][x]),second_source_row=int(d['source'][y]),allocated_base=amount(q),delay_seconds=lag/NS))
    coverage['direct']=dict(all_pairs=len(pairs),matching_tested=sum(r['matching_tested'] for r in pair_rows),
                            graph_edges=graph.number_of_edges(),windows_seconds=windows)
    progress('Groups',40,'Discover connected groups; check chronological triangles and external-only offset.')
    # Quantity strata use actual units, independent of the input's inferred decimal scale.
    decade=np.array([len(str(int(q)))-1-(len(str(qs))-1) for q in d['q']])
    _,strata=np.unique(np.column_stack(((d['t']-d['origin'])//(c['horizon_seconds']*NS),d['side'],decade)),axis=0,return_inverse=True)
    totals=np.bincount(strata);groups=[];cycle_rows=[]
    components=sorted((sorted(g) for g in nx.connected_components(graph) if len(g)>=3),key=lambda g:(-len(g),g))
    for members in components:
        if len(members)>LIMITS['triangle_group_size']:
            warnings.append(f'A {len(members)}-account component exceeds the 25-account triangle limit; no cycle conclusion was made.');continue
        internal=np.isin(d['buyer'],members)&np.isin(d['seller'],members);idx=np.flatnonzero(internal)
        cycles=triangles(d,idx,members,c['horizon_seconds']);volume=int(sum(d['q'][idx]));cycle_volume=3*sum(r[3] for r in cycles)
        ref=group_reference(members,d,strata,totals,rng,draws=c['reference_draws'])
        external=np.isin(d['buyer'],members)^np.isin(d['seller'],members)
        ext=np.flatnonzero(external);signed=[int(d['q'][i])*(1 if d['buyer'][i] in members else -1) for i in ext]
        flow=defaultdict(int)
        for i,q in zip(ext,signed):flow[int((d['t'][i]-d['origin'])//(c['horizon_seconds']*NS))]+=q
        denominator=sum(abs(v) for v in signed);offset=1-sum(abs(v) for v in flow.values())/denominator if denominator else None
        item=add('Group circulation',f'{len(members)}-account reciprocal group',members,
          f'{len(idx)} internal fills; {cycle_volume/volume:.1%} of internal base allocated to chronological triangles.',
          'Combining concentration and chronological quantity compatibility warrants review; the internal group net is mechanically zero.',
          'Legitimate related desks, similar strategies and venue microstructure remain possible.',
          'Check individual external activity, ownership, source provenance and the conditional-reference assumptions.',idx.tolist(),
          dict(triangle_share=cycle_volume/volume,pooled_net_base=amount(sum(accounts[u]['buy']-accounts[u]['sell'] for u in members)),
               external_offset=offset,reference=ref,observed_expected=len(idx)/ref['expected_internal_executions'] if ref['expected_internal_executions'] else None))
        groups.append(item['id'])
        for x,y,z,q in cycles:cycle_rows.append(dict(finding_id=item['id'],first_source_row=int(d['source'][x]),second_source_row=int(d['source'][y]),third_source_row=int(d['source'][z]),allocated_base=amount(q)))
    coverage['groups']=dict(components=len(components),triangle_groups_tested=len(groups),reference_draws=c['reference_draws'])
    progress('Execution behavior',55,'Group fills into timestamp/taker/side bundles; look for sustained alternation.')
    p=packets(d);users=by_user(p);episode_rows=[]
    for u,indices in users.items():
        if len(indices)<c['min_episode_bundles']:continue
        modal,modal_count=Counter(int(p['q'][i]) for i in indices).most_common(1)[0];current=[]
        def finish():
            if len(current)<c['min_episode_bundles']:return
            switches=sum(p['side'][a]!=p['side'][b] for a,b in zip(current,current[1:]))/(len(current)-1)
            if switches<c['min_alternation'] or int(p['t'][current[-1]])-int(p['t'][current[0]])<5*NS:return
            rows=sorted({int(j) for k in current for j in packet_rows(p,k)})
            net=sum(int(p['q'][k])*(1 if p['side'][k] else -1) for k in current)
            add('Alternation',f'{labels[u]} · alternating execution',[u],
                f'{len(current)} bundles; {switches:.1%} side alternation; episode net {amount(net)} base.',
                'Consistent with a regular execution process, not proof of a bot or artificial volume.',
                'Inventory control, market making and execution algorithms can alternate sides.',
                'Compare the episode with full-account net flow and inspect counterparties and fees.',rows,
                dict(bundle_count=len(current),switch_share=switches,episode_net_base=amount(net),modal_quantity=amount(modal)))
        for raw in indices:
            k=int(raw);inside=modal<=2*p['q'][k]<=3*modal
            contiguous=not current or 0<int(p['t'][k])-int(p['t'][current[-1]])<=c['episode_gap_seconds']*NS
            if not inside or not contiguous:finish();current=[]
            if inside:current.append(k)
        finish()
    coverage['bundles']=dict(total=len(p['t']),accounts=len(users),quantity_band='0.5–1.5 times account modal bundle quantity')
    progress('Indirect coordination',68,'Compare signed-minute flows; test isolated following and shifted references.')
    candidates=[];relationship_rows=[]
    eligible=sorted((u for u,ix in users.items() if len(ix)>=c['min_bundle_count']),key=lambda u:(-len(users[u]),u))
    minutes=(int(d['t'][-1])-int(d['origin']))//(60*NS)+1
    chosen=eligible[:min(c['max_indirect_accounts'],max(0,LIMITS['indirect_cells']//minutes))] if c['indirect'] else []
    if len(chosen)<len(eligible):warnings.append(f'Indirect coverage: {len(chosen)} of {len(eligible)} eligible accounts, selected by taker-bundle count. No conclusion for omitted accounts.')
    if len(chosen)>=2:
        ix_lookup={u:k for k,u in enumerate(chosen)};scores=[];overlaps=[]
        for view in ['quantity','count']:
            flow=np.zeros((len(chosen),minutes),dtype=float)
            for u in chosen:
                ix=users[u];bins=(p['t'][ix]-d['origin'])//(60*NS)
                values=np.array([float(p['q'][i])/qs for i in ix]) if view=='quantity' else np.ones(len(ix))
                np.add.at(flow[ix_lookup[u]],bins,np.where(p['side'][ix],values,-values))
            score,overlap=covariance(flow);scores.append(score);overlaps.append(overlap)
        for a in range(len(chosen)):
            for b in range(a+1,len(chosen)):
                ua,ub=chosen[a],chosen[b]
                if (min(ua,ub),max(ua,ub)) in pairs:continue
                supported=[v for v in range(2) if overlaps[v][a,b]>=20]
                if not supported:continue
                view=max(supported,key=lambda v:abs(scores[v][a,b]));score=float(scores[view][a,b])
                if abs(score)>=.7:candidates.append((abs(score),ua,ub,score,view))
        candidates.sort(reverse=True)
        if len(candidates)>LIMITS['indirect_candidates']:warnings.append('Indirect candidate matching was capped at the strongest 500 flow candidates; coverage is recorded.')
        origin=int(d['origin'])
        for _,a,b,score,view in candidates[:LIMITS['indirect_candidates']]:
            direction='same' if score>0 else 'opposite';tol=None if direction=='same' else c['size_tolerance']
            options=[]
            for leader,follower in [(a,b),(b,a)]:
                hits=match_events(p,users[leader],users[follower],direction,c['following_seconds'],tol)
                options.append((len(hits),leader,follower,hits))
            _,leader,follower,hits=max(options,key=lambda x:x[0]);coverage_share=len(hits)/len(users[follower])
            if len(hits)<10 or coverage_share<(.5 if direction=='same' else .15):continue
            refs=[];times=p['t'][users[follower]];hour=(times-origin)//(3600*NS)
            for draw in range(c['reference_draws']):
                offsets=rng.integers(37,1801,size=int(hour.max())+1)*NS
                shifted=origin+hour*(3600*NS)+(times-origin+offsets[hour])%(3600*NS)
                refs.append(len(match_events(p,users[leader],users[follower],direction,c['following_seconds'],tol,right_times=shifted)))
            if len(hits)<=3*max(refs):continue
            source=sorted({int(j) for h in hits for k in h[:2] for j in packet_rows(p,k)})
            item=add('Same-side following' if direction=='same' else 'Opposite-side following',
              f'{labels[leader]} → {labels[follower]}',[leader,follower],
              f'{len(hits)} isolated matches; median delay {float(np.median([h[2]/NS for h in hits])):.4g} seconds; no direct trades.',
              'Temporal coordination survives this local shifted reference. Candidate selection is not globally calibrated.',
              'Copy trading, hedging, shared signals, shared software and feed transformation remain possible.',
              'Validate source provenance and compare against broader discovery controls before escalation.',source,
              dict(matches=len(hits),follower_coverage=coverage_share,local_reference_max=max(refs),flow_cosine=score,view=['quantity','count'][view]))
            for left,right,lag,gap in hits:relationship_rows.append(dict(finding_id=item['id'],leader=labels[leader],follower=labels[follower],leader_source_rows='|'.join(str(int(d['source'][j])) for j in packet_rows(p,left)),follower_source_rows='|'.join(str(int(d['source'][j])) for j in packet_rows(p,right)),delay_seconds=lag/NS,relative_quantity_gap=gap))
    coverage['indirect']=dict(enabled=c['indirect'],eligible_accounts=len(eligible),included_accounts=len(chosen),potential_pairs=len(chosen)*(len(chosen)-1)//2,flow_candidates=len(candidates),matched_candidates=min(len(candidates),LIMITS['indirect_candidates']),reference_draws=c['reference_draws'],global_discovery_calibration=False)
    progress('Source checks',88,'Identify outside witnesses without assuming duplication or copying direction.')
    buckets=defaultdict(list)
    for i in range(count):buckets[int(d['t'][i]),int(d['p'][i]),int(d['side'][i])].append(i)
    witnessed=Counter();witness_rows=[]
    for values in buckets.values():
        if len(values)<2:continue
        makers=Counter(int(d['maker'][i]) for i in values);takers=Counter(int(d['taker'][i]) for i in values)
        both=Counter((int(d['maker'][i]),int(d['taker'][i])) for i in values)
        for i in values:
            m,t=int(d['maker'][i]),int(d['taker'][i])
            if len(values)-makers[m]-takers[t]+both[m,t]<=0:continue
            witnessed[m]+=1
            if m!=t:witnessed[t]+=1
            j=next(j for j in values if d['maker'][j]!=m and d['taker'][j]!=t)
            witness_rows.append(dict(source_row=int(d['source'][i]),witness_source_row=int(d['source'][j]),same_quantity=bool(d['q'][i]==d['q'][j])))
    for u,seen in witnessed.items():
        if accounts[u]['fills']>=c['min_pair_fills'] and seen/accounts[u]['fills']>=.95:
            idx=np.flatnonzero((d['buyer']==u)|(d['seller']==u)).tolist()
            add('Feed coincidence',f'{labels[u]} · outside feed witnesses',[u],
                f'{seen} of {accounts[u]["fills"]} account fills have an outside witness at the same time, price and taker side.',
                'This is a source-validation lead, not proof of execution copying or misconduct.',
                'Correlated executions, reporting transformations or constructed data are possible.',
                'Obtain execution IDs, sequence numbers and source transformation logs.',idx)
    coverage['source']=dict(witnessed_fills=len(witness_rows),self_match_fills=len(self_rows))
    progress('Export',96,'Write evidence, sensitivity, configuration and reproducible run manifest.')
    account_rows=[dict(account=a['id'],fills=a['fills'],maker_share=a['maker_fills']/a['fills'],
        buy_base=amount(a['buy']),sell_base=amount(a['sell']),net_base=amount(a['buy']-a['sell']),quote_notional=quote(a['quote']),counterparties=len(a['partners'])) for a in accounts]
    account_rows.sort(key=lambda a:float(a['quote_notional']),reverse=True)
    account_lookup={a['account']:a for a in account_rows}
    adjacency=defaultdict(list)
    for r in pair_rows:
        edge=dict(a=r['account_a'],b=r['account_b'],quote=r['quote'],fills=r['fills'])
        adjacency[edge['a']].append(edge);adjacency[edge['b']].append(edge)
    for edges in adjacency.values():edges.sort(key=lambda e:float(e['quote']),reverse=True)
    for f in findings:
        members=set(f['accounts']);chosen_edges={}
        for u in f['accounts']:
            for e in adjacency[u]:
                if e['a'] in members and e['b'] in members:chosen_edges[e['a'],e['b']]=e
            for e in adjacency[u][:5]:chosen_edges[e['a'],e['b']]=e
        ids=members|{u for e in chosen_edges.values() for u in [e['a'],e['b']]}
        edges=list(chosen_edges.values())
        if f['detector'] in ['Same-side following','Opposite-side following']:
            edges.append(dict(a=f['accounts'][0],b=f['accounts'][1],quote='0',fills=0,temporal=True))
        f['network']=dict(nodes=[account_lookup[u] for u in sorted(ids)],edges=edges)
    normalized_fields=list(record(0));write_csv(out/'accounts.csv',account_rows,list(account_rows[0]))
    write_csv(out/'pairs.csv',pair_rows,['account_a','account_b','fills','base','quote','imbalance','min_reciprocal_share','matching_tested','matched_share'])
    write_csv(out/'evidence.csv',evidence,['finding_id']+normalized_fields)
    write_csv(out/'bilateral-allocations.csv',allocation_rows,['finding_id','first_source_row','second_source_row','allocated_base','delay_seconds'])
    write_csv(out/'triangle-allocations.csv',cycle_rows,['finding_id','first_source_row','second_source_row','third_source_row','allocated_base'])
    write_csv(out/'relationships.csv',relationship_rows,['finding_id','leader','follower','leader_source_rows','follower_source_rows','delay_seconds','relative_quantity_gap'])
    write_csv(out/'sensitivity.csv',sensitivity,['account_a','account_b','window_seconds','matched_leg_share'])
    write_csv(out/'outside-witnesses.csv',witness_rows,['source_row','witness_source_row','same_quantity'])
    write_csv(out/'findings.csv',[{**f,'accounts':'|'.join(f['accounts']),'metrics':json.dumps(f['metrics'])} for f in findings],['id','detector','title','accounts','observed','interpretation','alternative','next_step','evidence_count','metrics'])
    methods=[dict(name='Reciprocity',rule='Minimum pair count, directional imbalance and reciprocal concentration; or at least 50% FIFO matching.',limit='Reversals also occur in legitimate short-term trading; no ownership inference.'),
      dict(name='Group circulation',rule='Connected reciprocal components of 3–25 accounts; strictly chronological capacity-constrained triangles.',limit='Greedy, not exhaustive. Conditional references test selected groups, not discovery. Larger groups are skipped explicitly.'),
      dict(name='Alternation',rule='Sustained bundles within 0.5–1.5× account modal quantity, positive gaps, minimum duration 5 seconds.',limit='Asset-relative exploratory band; endpoint selection and market making can generate small net flows.'),
      dict(name='Indirect following',rule='Two signed-minute flow views, |cosine|≥0.7, 20 coactive minutes, no direct trades; isolated one-to-one following.',limit='Coverage limits and candidate cap apply. Local reference only; no global false-positive calibration.'),
      dict(name='Feed coincidence',rule='Different maker and taker at identical timestamp, price and taker side; quantity not required.',limit='Fill-level witness rate, not the challenge report’s timestamp/side-group rate. Does not establish synthetic data or copying.')]
    fixed_rules=dict(indirect_min_coactive_minutes=20,indirect_min_abs_cosine=.7,indirect_min_matches=10,
        indirect_min_follower_coverage_same=.5,indirect_min_follower_coverage_opposite=.15,
        indirect_observed_to_max_reference_multiplier=3,independent_rotation_seconds=[37,1800],
        flow_bin_seconds=60,reference_rotation_bin_seconds=3600,episode_modal_quantity_band=[.5,1.5],
        episode_min_duration_seconds=5,feed_fill_witness_rate=.95,rapid_fifo_share=.5,
        indirect_selection='Highest taker-bundle counts; stable textual-ID tie break')
    manifest=dict(engine_version='0.1.0',source_sha256=digest,configuration=c,fixed_rules=fixed_rules,mapping=mapping,quality=quality,coverage=coverage,limits=LIMITS,
      warnings=warnings,methods=methods,seed=c['seed'],precision='Dynamic exact integer amount scales; float statistical summaries',
      caveats=['One pair per run.','Duplicate rows retained.','Observed net flow is not actual balance.','No fraud probability or confirmed wash-volume estimate.','Evidence overlaps across detectors and must not be summed.','Spreadsheet formula prefixes are escaped only in CSV text exports.'],
      reuse=['scripts/investigate.py:fifo','scripts/investigate_groups.py:triangles,group_reference','scripts/extended_common.py:packets','scripts/extended_coordination.py:covariance,match_events'])
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2,allow_nan=False),encoding='utf-8')
    text=['# Execution-data investigation','',f'Source SHA256: `{digest}`','',f'{count:,} valid executions; {n:,} accounts; {len(findings)} exploratory findings.','',
          '## Method','']
    for m in methods:text.extend([f'### {m["name"]}',m['rule'],m['limit'],''])
    text.extend(['## Findings',''])
    for f in findings:text.extend([f'### {f["id"]}: {f["title"]}',f['observed'],f['interpretation'],'Alternative: '+f['alternative'],'Next step: '+f['next_step'],''])
    text.extend(['## Configuration','```json',json.dumps(c,indent=2),'```','## Limits',*manifest['caveats'],*warnings])
    (out/'report.md').write_text('\n'.join(text),encoding='utf-8')
    top_labels={r['account'] for r in account_rows[:50]}
    map_edges=[dict(a=r['account_a'],b=r['account_b'],quote=r['quote'],fills=r['fills']) for r in pair_rows if r['account_a'] in top_labels and r['account_b'] in top_labels]
    result=dict(manifest=manifest,findings=findings,accounts=account_rows[:500],account_rows_total=len(account_rows),
                map=dict(nodes=account_rows[:50],edges=sorted(map_edges,key=lambda e:float(e['quote']),reverse=True)[:200]),
                counts=dict(Counter(f['detector'] for f in findings)),findings_total=len(findings),
                evidence_rows=len(evidence),base_volume=amount(sum(d['q'])),quote_notional=quote(sum(d['q']*d['p'])))
    (out/'result.json').write_text(json.dumps(result,allow_nan=False),encoding='utf-8')
    progress('Complete',100,'Analysis and evidence exports are ready.')
    return result
