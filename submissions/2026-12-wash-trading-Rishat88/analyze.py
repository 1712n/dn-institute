"""Reproduce the four case studies from the original execution CSV."""
from collections import defaultdict, Counter
from pathlib import Path
import hashlib
import sys
import random

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


# Enumerate simple directed circuits anchored at the earliest execution.
# Time inside a circuit need not increase. Strict ordering is flagged separately.
def circuits(frame,window=300000,ratio=1.1):
    rows=list(frame[['ms','src','dst','q','line']].itertuples(index=False,name=None))
    result=[]
    def walk(v,path,visited,lo,hi):
        for j in graph.get(v,[]):
            _,_,w,q,_=rows[j]
            low,high=min(lo,q),max(hi,q)
            if high>ratio*low+1e-8: continue
            if w==root:
                if len(path)>=2: result.append(tuple(rows[u][4] for u in path+[j]))
            elif w not in visited and len(path)<9:
                walk(w,path+[j],visited|{w},low,high)
    for i,(t,root,b,q,line) in enumerate(rows):
        graph=defaultdict(list)
        for j in range(i+1,len(rows)):
            if rows[j][0]-t>window: break
            if rows[j][0]>t and q/ratio-1e-8<=rows[j][3]<=ratio*q+1e-8:
                graph[rows[j][1]].append(j)
        walk(b,[i],{root,b},q,q)
    return result
def select(paths):
    used=set()
    for path in sorted(paths,key=lambda p:(-len(p),max(p)-min(p),p)):
        if used.isdisjoint(path):
            used.update(path)
            yield path


source = Path(sys.argv[1])
if hashlib.sha256(source.read_bytes()).hexdigest() != '4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414':
    raise ValueError('Expected the original, unmodified CSV from issue 1236')
out = Path(__file__).parent / 'results'
out.mkdir(exist_ok=True)

def save(frame, name):
    frame.round(8).to_csv(out / (name + '.csv'), index=False, lineterminator='\n')

d = pd.read_csv(source)
d.columns = ['t','p','q','s','a','b']  # price, quantity, taker side, taker and maker IDs
d['t'] = pd.to_datetime(d.t)
d['line'] = d.index + 2
d['ms'] = d.t.astype('int64') // 1000000
d['day'] = d.t.dt.day
d['x'] = np.where(d.s == 'BUY',d.q,-d.q)
d['src'] = np.where(d.x > 0,d.b,d.a)
d['dst'] = np.where(d.x > 0,d.a,d.b)
d['i'] = np.minimum(d.a,d.b)
d['j'] = np.maximum(d.a,d.b)
clean = d.drop_duplicates(['t','p','q','s','a','b'])
assert len(d)==634866 and len(clean)==628170 and d.t.is_monotonic_increasing
assert not (d.a==d.b).any()
total = d.groupby('a').q.sum().add(d.groupby('b').q.sum(),fill_value=0)
print('Rows, users, base volume:',len(d),len(total),d.q.sum())

# Parallel prints involving four distinct accounts.
keys = ['ms','p','s']
z = d[d.duplicated(keys,keep=False)][keys+['a','b','line']]
w = z.merge(z,on=keys)
w = w[(w.a_x!=w.a_y)&(w.a_x!=w.b_y)&(w.b_x!=w.a_y)&(w.b_x!=w.b_y)]
d['parallel'] = d.line.isin(w.line_x)
legs = pd.concat([d[['ms','parallel']].assign(user=d[role]) for role in ['a','b']])
coverage = legs.groupby(['user','ms']).parallel.max().groupby('user').agg(['size','mean'])
print('Parallel print rate:',d.parallel.mean())
print(coverage[coverage['size']>=15].nlargest(5,'mean'))

# Group membership fixed after the exploratory graph and timing screens.
groups = {
    'A':[58,8240],
    'B':[248,1515,1818,2935,4476,6435,6524,7375,9812,10189],
    'C':[1126,1312,2335,3192,4197,4823,8459,8635,8665,9260,10407,10503],
    'D':[273,951,1424,1698,5688,6155,6176,8826],
    'K':[3044,10228],
}
summaries=[]
for label,team in groups.items():
    ta,mb = d.a.isin(team),d.b.isin(team)
    inner = d[ta&mb]
    events = d[ta].drop_duplicates(['ms','a'])
    shared = events.ms.duplicated(keep=False).sum()
    def change(frame):
        return frame.loc[frame.dst.isin(team),'q'].sum()-frame.loc[frame.src.isin(team),'q'].sum()
    summaries.append([label,' '.join(map(str,team)),len(inner),inner.q.sum(),
                      inner.q.sum()/d[ta|mb].q.sum(),len(events),shared,change(d),change(clean)])
summary = pd.DataFrame(summaries,columns='group accounts internal_rows internal_base internal_fraction taker_times simultaneous net_base net_deduplicated'.split())
save(summary,'groups')

# Consecutive non-overlapping round trips.
pair = d[(d.i==58)&(d.j==8240)]
first,second = [pair.iloc[i::2].reset_index(drop=True) for i in [0,1]]
assert (first.src==second.dst).all() and (first.q==second.q).all()
assert d[d.a.isin(groups['A'])|d.b.isin(groups['A'])].parallel.all()
cycles = pd.DataFrame(dict(open_line=first.line,close_line=second.line,first_seller=first.src,
                           base_each_way=first.q,seconds=(second.ms-first.ms)/1000))
save(cycles,'returns')
print('Round trips:',len(cycles),cycles.seconds.median(),(abs(pair.t-pair.t.dt.round('5min'))<=pd.Timedelta(seconds=10)).sum())

# Screen all ordered pairs of aggressive events within five seconds.
e = d.groupby(['ms','a','s'],as_index=False).agg(q=('q','sum'),x=('x','sum'),line=('line','min'),day=('day','first'))
time = e.ms.to_numpy()
lo = np.searchsorted(time,time,side='right')
hi = np.searchsorted(time,time+5000,side='right')
counts = hi-lo
i = np.repeat(np.arange(len(e)),counts)
j = np.arange(len(i))+np.repeat(lo-(np.cumsum(counts)-counts),counts)
q,a,x = e.q.to_numpy(),e.a.to_numpy(),e.x.to_numpy()
keep = (a[i]!=a[j])&(x[i]*x[j]<0)&(np.minimum(q[i],q[j])>=100)
left,right = i[keep],j[keep]
matches = pd.DataFrame(dict(leader=a[left],follower=a[right],first_line=e.line.values[left],
                            second_line=e.line.values[right],first_signed=x[left],second_signed=x[right],
                            delay_ms=time[right]-time[left]))
matches['difference'] = abs(matches.first_signed+matches.second_signed)/np.maximum(q[left],q[right])
valid = matches[matches.difference<=.01+1e-10]
print(valid.groupby(['leader','follower']).size().nlargest(3))
selected = valid[(valid.leader==3044)&(valid.follower==10228)]
assert len(selected)==60 and selected.first_line.is_unique and selected.second_line.is_unique
save(selected,'opposite_events')
print('Lag, max mismatch, total:',selected.delay_ms.median(),selected.difference.max(),
      (selected.first_signed.abs()+selected.second_signed.abs()).sum())

# Vary the follower quantities while retaining times, days and sides.
rng = np.random.default_rng(42)
b = e[e.a==10228]
cand = matches[(matches.leader==3044)&(matches.follower==10228)]
null=[]
for _ in range(1000):
    perm = b.groupby(['day','s']).q.transform(lambda series:rng.permutation(series.values))
    y = cand.second_line.map(dict(zip(b.line,perm)))
    v = cand.first_signed.abs()
    null.append(int(((y>=100)&(np.minimum(v,y)>=.99*np.maximum(v,y)-1e-8)).sum()))
print('Opposite size control:',np.mean(null),max(null))

# Directed cycles, retaining each execution at most once.
network = d[d.a.isin(groups['B'])&d.b.isin(groups['B'])]
assert network.ms.is_unique
paths = list(select(circuits(network)))
details=[]
for n,path in enumerate(paths,1):
    rows = d.iloc[np.array(path)-2]
    assert np.array_equal(rows.dst,np.roll(rows.src,-1))
    details.append([n,len(path),' '.join(map(str,path)),' '.join(map(str,rows.src)),
                    rows.ms.is_monotonic_increasing,(rows.ms.max()-rows.ms.min())/1000,rows.q.sum()])
routes = pd.DataFrame(details,columns='cycle length source_lines sellers chronological span_seconds base'.split())
save(routes,'circuits')
print(routes.groupby('length').agg({'cycle':'size','chronological':'sum','base':'sum'}))
flip = random.Random(1236)
baseline=[]
for trial in range(100):
    sample = network.copy()
    mask = np.array(flip.choices([True,False],k=len(network)))
    sample.loc[mask,['src','dst']] = sample.loc[mask,['dst','src']].values
    baseline.append(Counter(map(len,select(circuits(sample)))))
reference = pd.DataFrame(baseline).reindex(columns=[3,4,5]).fillna(0)
print(reference.mean())

# Timing control: retain every observed slot and group count per minute and side.
slots = d.drop_duplicates(['ms','a','s']).copy()
slots['minute'] = slots.ms//60000
slots = slots.sort_values(['minute','s','ms'])
bins = slots.groupby(['minute','s'],sort=False).ngroup().to_numpy()
batch = pd.factorize(slots.ms)[0]
rng = np.random.default_rng(20261223)
timing=[]
for label in ['C','D']:
    idx = np.flatnonzero(slots.a.isin(groups[label]))
    sizes = np.bincount(bins)
    starts = np.cumsum(sizes)-sizes
    def simultaneous(index):
        return (np.bincount(batch[index])[batch[index]]>1).sum()
    flat = np.flatnonzero(np.isin(bins,np.unique(bins[idx])))
    key = bins[flat]
    keep = np.bincount(bins[idx],minlength=len(sizes))[key]
    ranks = flat-starts[key]
    scores=[]
    for trial in range(100):
        order = np.lexsort((rng.random(len(flat)),key))
        scores.append(simultaneous(flat[order][ranks<keep]))
    timing.append([label,len(idx),simultaneous(idx),np.mean(scores),max(scores)])
table = pd.DataFrame(timing,columns='group slots observed control_mean control_max'.split())
save(table,'timing')
print(table)

fig,axes=plt.subplots(2,2,figsize=(11,7),layout='constrained')
blue,red,gray='#136a75','#bc492b','#a1b5c8'
for ax in axes.flat:
    ax.spines[['top','right']].set_visible(False)
    ax.grid(axis='y',alpha=.18)
    ax.set_axisbelow(True)
ax=axes[0,0]
ax.scatter(range(1,238),cycles.seconds/60,s=12,color=blue)
ax.set(title='58 and 8240  |  Time to reverse the trade',xlabel='Round trip in time order',ylabel='Minutes')
ax=axes[0,1]
ax.scatter(selected.delay_ms/1000,selected.difference*100,color=blue,s=19)
ax.set(title='3044 and 10228  |  Opposite trades',xlabel='Delay in seconds',ylabel='Size difference (%)',xlim=(0,5),ylim=(0,1))
ax=axes[1,0]
pos=np.arange(3)
ax.bar(pos-.19,routes.groupby('length').size(),.38,color=blue,label='Observed')
ax.bar(pos+.19,reference.mean(),.38,color=gray,label='Random direction, mean')
ax.set(title='Group B  |  Directed cycles',xticks=pos,xticklabels=['3 accounts','4 accounts','5 accounts'],ylabel='Cycles')
ax.legend(frameon=False)
ax=axes[1,1]
pos=np.arange(2)
ax.bar(pos-.19,table.observed/table.slots*100,.38,color=red,label='Observed')
ax.bar(pos+.19,table.control_mean/table.slots*100,.38,color=gray,label='Random slots, mean')
ax.set(title='Groups C and D  |  Same millisecond',xticks=pos,xticklabels=['C','D'],ylabel='Shared slots (%)',ylim=(0,108))
ax.legend(frameon=False,ncol=2,fontsize=9)
fig.savefig(out/'evidence.png',dpi=125)

