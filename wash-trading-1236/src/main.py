from pathlib import Path
import argparse
import numpy as np
import pandas as pd
from .data_validation import read
from .exploratory_analysis import profiles, bars
from .network_analysis import KEY, pairs, screen, cycles
from .anomaly_detection import clock_test, validation
from .risk_scoring import score

ROOT = Path(__file__).resolve().parents[1]


def save(frame, name):
    frame.to_csv(ROOT/"findings"/(name+".csv"), float_format="%.9f")


def run(path):
    d, digest = read(path)
    a = profiles(d)
    p = pairs(d,a)
    edges = screen(p)
    group = sorted(set(np.ravel(edges[edges.common>0].index.to_frame(index=False).values)))
    assert len(group)==10 and (58,8240) in edges.index
    internal = d.lo.isin(group)&d.hi.isin(group)
    direct = (d.lo==58)&(d.hi==8240)
    z = d[internal|direct].copy()
    z["detection"] = np.where(direct.loc[z.index],"scheduled reversals","dense network")
    g = z.groupby(KEY)
    last = g.cumcount().mod(2).eq(1)&z.signed.eq(-g.signed.shift())&z.time.gt(g.time.shift())
    z["exact"] = last | last.groupby([z.lo,z.hi]).shift(-1,fill_value=False)
    z["block"] = (g.cumcount()//2+1).where(direct).astype("Int64")
    z["clock_error_s"] = (z.time-z.time.dt.round("5min")).dt.total_seconds()
    keys = ["time","price","side"]
    independent = d[~d.lo.isin([58,8240])&~d.hi.isin([58,8240])]
    lookup = independent.reset_index().groupby(keys).csv_line.first()
    z["outside_line"] = lookup.reindex(pd.MultiIndex.from_frame(z[keys])).to_numpy()
    z["outside_line"] = z.outside_line.where(direct).astype("Int64")
    a = score(a,z)
    a["interpretation"] = a.risk.map({"High":"Exact reversals; verify feed construction and common control",
        "Medium":"Network concentration; test shared liquidity provision and ownership",
        "Low":"Outside selected patterns; no assurance"})
    for key in KEY:
        z[key+"_score"] = z[key].map(a.score)
        z[key+"_risk"] = z[key].map(a.risk)
    z["quote"] = z.quote_ticks/100000
    pair = p.loc[z.groupby(KEY).size().index].copy()
    pair["seed"] = pair.index.isin(edges.index)
    pair["detection"] = z.groupby(KEY).detection.first()
    assert z.index.is_unique and abs(pair.gross.sum()-z.base.sum())<1e-6
    assert abs(a.review_base.sum()-2*z.base.sum())<1e-6
    save(pair,"suspicious_account_pairs")
    save(a,"account_metrics")
    save(a[a.review_trades>0],"suspicious_accounts")
    save(z.drop(columns=["lots","quote_ticks","signed"]),"suspicious_transactions")
    slots = clock_test(d,d[direct])
    save(slots,"clock_slots")
    save(validation(d[direct],slots),"randomization")
    counts, detail = cycles(d[internal])
    save(counts,"cycles")
    save(detail.rename_axis("loop"),"loop_detail")
    save(cycles(d[internal],local=True)[0],"cycles_local")
    profile = pd.Series(dict(first=d.time.min(),last=d.time.max(),gap_end=d.time.loc[d.time.diff().idxmax()],
        gap_seconds=d.time.diff().dt.total_seconds().max(),makers=d.maker.nunique(),takers=d.taker.nunique(),
        accounts=len(a),flat=(a.net==0).sum(),price_levels=d.price.nunique(),sizes=d.base.nunique(),
        min_price=d.price.min(),max_price=d.price.max(),median_price=d.price.median(),
        min_base=d.base.min(),max_base=d.base.max(),median_base=d.base.median(),
        mode_base=d.base.mode()[0],mode_count=d.base.value_counts().max(),
        perfect_pairs=((p.times>=20)&(p.coverage==1)).sum(),
        cluster_shared=(d.groupby(["time","price","side"]).taker.transform("nunique")[internal]>1).sum(),
        buys=d.side.eq("BUY").sum(),sells=d.side.eq("SELL").sum()),name="value")
    save(profile.rename_axis("metric"),"profile")
    repeat = d.groupby(KEY+["price","base"]).time.nunique().nlargest(10)
    save(repeat.rename("timestamps"),"repeated_terms")
    d["review_base"] = d.base.where(internal|direct,0)
    for freq in ["5min","h"]:
        save(bars(d,freq),"market_"+freq)
    summary = []
    for name, mask in {"market":d.base>0,"self":d.lo==d.hi,"duplicate":d.duplicate,
                       "pair":direct,"network":internal,"union":internal|direct,
                       "external_group":d.lo.isin(group)^d.hi.isin(group),
                       "external_pair":d.lo.isin([58,8240])^d.hi.isin([58,8240])}.items():
        w = d[mask]
        summary.append([name,len(w),w.lots.sum()/10,w.quote_ticks.sum()/100000,
                        w.time.nunique(),len(w.groupby(KEY)),w.lots.sum()/d.lots.sum(),digest])
    save(pd.DataFrame(summary,columns=["scope","rows","base","quote","timestamps","pairs",
                                       "base_share","sha256"]).set_index("scope"),"investigation_summary")
    checks = []
    for dedup in [False,True]:
        w = d[~d.duplicate] if dedup else d
        pp = pairs(w,profiles(w)) if dedup else p
        for share,count,bal in [(.05,20,.5),(.04,20,.5),(.06,20,.5),(.05,10,.5),
                                (.05,30,.5),(.05,20,.75),(.1,20,.5)]:
            e = screen(pp,share,count,bal)
            ids = sorted(set(e[e.common>0].index.to_frame(index=False).values.flatten()))
            checks.append([dedup,share,count,bal,len(e),(58,8240) in e.index,len(ids),
                           " ".join(map(str,ids)),w.lots.sum()/10])
    save(pd.DataFrame(checks,columns=["dedup","share","times","balance","edges","lead",
                                      "network_ids","members","market_base"]),"sensitivity")
    print(a.risk.value_counts())
    from .visualization import plot
    plot(ROOT)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data",type=Path,default=ROOT.parent/"xms-challenge-data.csv")
    run(parser.parse_args().data)
