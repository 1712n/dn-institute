import numpy as np
import pandas as pd


def clock_test(d,z):
    # Use all 12 five-minute marks per hour, including empty slots.
    slots = pd.date_range(z.time.min().normalize(), z.time.max().normalize()+pd.Timedelta(days=1),
                          freq="5min",inclusive="left")
    outside = d[~d.taker.isin([58,8240]) & ~d.maker.isin([58,8240])]
    times = np.unique(outside.time.to_numpy(dtype="datetime64[ms]").astype("int64"))
    grid = slots.to_numpy(dtype="datetime64[ms]").astype("int64")
    s = pd.DataFrame(index=slots.rename("mark"))
    s["present"] = slots.isin(z.time.dt.round("5min")).astype(int)
    assert s.present.sum()==len(z)
    for sec in [5,10,12,15]:
        s[f"events_{sec}"] = (np.searchsorted(times,grid+1000*sec,"right")-
                             np.searchsorted(times,grid-1000*sec))
    return s


def validation(z,slots,trials=999):
    rng = np.random.default_rng(1236)
    # Conditional randomization preserves each hour's size multiset and signs.
    blocks = list(z.groupby(z.time.dt.floor("h")).indices.values())
    values = z.signed.to_numpy()
    y = slots.present.to_numpy().reshape(-1,12)
    n = slots.events_12.to_numpy().reshape(-1,12)
    rows = []
    for k in range(trials+1):
        v = values.copy()
        occupied = y
        if k:
            for idx in blocks:
                v[idx] = np.sign(values[idx])*rng.permutation(abs(values[idx]))
            occupied = np.array([np.roll(row,rng.integers(12)) for row in y])
        rows.append(((v[::2]==-v[1::2]).sum(), ((n==0)*occupied).sum()))
    return pd.DataFrame(rows,columns=["rounds","empty_hits"]).rename_axis("draw")
