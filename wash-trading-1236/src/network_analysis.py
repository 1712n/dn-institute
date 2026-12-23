from collections import defaultdict
import numpy as np
import pandas as pd

KEY = ["lo","hi"]


def pairs(d, a):
    g = d.groupby(KEY)
    p = g.agg(trades=("lots","size"), times=("time","nunique"), gross=("lots","sum"),
              net_lo=("signed","sum"), sizes=("lots","nunique"), prices=("price","nunique"))
    p["balance"] = 1-p.net_lo.abs()/p.gross
    p[["gross","net_lo"]] = p[["gross","net_lo"]]/10
    for k in KEY:
        p[k+"_share"] = p.gross/a.gross.reindex(p.index.get_level_values(k)).to_numpy()
    p["mutual"] = p[["lo_share","hi_share"]].min(axis=1)
    # Fixed, non-overlapping blocks starting at first observation.
    ok = g.cumcount().mod(2).eq(1) & d.signed.eq(-g.signed.shift()) & d.time.gt(g.time.shift())
    p["rounds"] = ok.groupby([d.lo,d.hi]).sum()
    p["coverage"] = 2*p.rounds/p.trades
    return p


def screen(p, share=.05, minimum=20, balance=.5):
    edges = p[(p.times>=minimum)&(p.mutual>=share)&(p.balance>=balance)].copy()
    neighbors = defaultdict(set)
    for i,j in edges.index:
        neighbors[i].add(j)
        neighbors[j].add(i)
    edges["common"] = [len(neighbors[i]&neighbors[j]) for i,j in edges.index]
    return edges[(edges.common>0)|(edges.coverage==1)].copy()


def cycles(z, trials=499, local=False):
    # Consecutive internal triples only. Shuffle directed edges within each hour.
    t = z.time.to_numpy(dtype="datetime64[ms]").astype("int64")
    blocks = np.split(np.arange(len(z)), np.where(np.diff(t//3600000))[0]+1)
    rng = np.random.default_rng(1236)
    b, s = z.buyer.to_numpy(), z.seller.to_numpy()
    valid = (t[2:]>t[1:-1]) & (t[1:-1]>t[:-2])
    span = t[2:]-t[:-2]
    counts = []
    strata = (t//900000)*2 + z.side.eq("BUY").to_numpy()
    order = np.argsort(strata,kind="stable")
    for k in range(trials+1):
        if local and k:
            idx = np.arange(len(z))
            idx[order] = np.lexsort((rng.random(len(z)),strata))
        else:
            idx = np.concatenate([rng.permutation(x) if k else x for x in blocks])
        x,y = s[idx], b[idx]
        closed = valid & (y[:-2]==x[1:-1]) & (y[1:-1]==x[2:]) & (y[2:]==x[:-2])
        counts.append([(closed & (span<=sec*1000)).sum() for sec in [60,300,900]])
        if k==0:
            starts = np.flatnonzero(closed)
            triples = starts[:,None]+np.arange(3)
            sizes = z.base.to_numpy()[triples]
            detail = pd.DataFrame(z.index.to_numpy()[triples],columns=["line1","line2","line3"])
            detail["seconds"] = span[starts]/1000
            detail["min_over_max"] = sizes.min(axis=1)/sizes.max(axis=1)
    return pd.DataFrame(counts, columns=["s60","s300","s900"]).rename_axis("draw"), detail
