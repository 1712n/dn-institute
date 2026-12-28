"""Shared exact-amount packet preparation for the post-review extended investigation."""
import csv
from pathlib import Path

import numpy as np

from investigate import ROOT, NS, Q_SCALE, QUOTE_SCALE, amount, load

EXT=ROOT/'outputs/extended'


def write(name,rows,columns=None):
    rows=list(rows)
    if columns is None:
        if not rows:
            raise ValueError(f'Empty output {name} requires schema')
        columns=list(rows[0])
    with (EXT/name).open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=columns);w.writeheader();w.writerows(rows)


def read(path):
    with (ROOT/path).open(encoding='utf-8',newline='') as f:
        return list(csv.DictReader(f))


def packets(d):
    """Timestamp/taker/side bundles, NOT verified exchange orders. Keep full source-fill membership."""
    n=int(max(d['buyer'].max(),d['seller'].max()))+1
    _,tid=np.unique(d['t'],return_inverse=True)
    key=(tid*n+d['taker'])*2+d['side']
    order=np.argsort(key,kind='stable')
    start=np.r_[0,np.flatnonzero(np.diff(key[order]))+1]
    first=order[start]
    p=dict(t=d['t'][first],user=d['taker'][first],side=d['side'][first],
           q=np.add.reduceat(d['q'][order],start),
           quote=np.add.reduceat((d['q']*d['p'])[order],start),
           fills=np.diff(np.r_[start,len(order)]),first=first,source_order=order,start=start)
    p['packet_id']=np.arange(len(first))
    return p


def packet_rows(p,k):
    start=int(p['start'][k]);stop=int(p['start'][k+1]) if k+1<len(p['start']) else len(p['source_order'])
    return p['source_order'][start:stop]


def by_user(p):
    order=np.argsort(p['user'],kind='stable')
    return {int(p['user'][part[0]]):part for part in np.split(order,np.flatnonzero(np.diff(p['user'][order]))+1)}


def iso(t):
    return str(np.datetime64(int(t),'ns'))
