"""Reproduce the descriptive screen for issue 1236 from the original CSV."""
import argparse
import hashlib
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
SHA256 = "4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414"
A, B = 58, 8240
BLUE, RED, TEAL = "#25476b", "#bb4427", "#00776b"


def read_tape(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        raise ValueError("Expected the original challenge CSV. Check the SHA-256 in README.md.")
    raw = pd.read_csv(path, dtype=str, na_filter=False)
    assert raw.columns.tolist() == "time_exchange price base_amount taker_side user_taker_id user_maker_id".split()
    assert raw.ne("").all().all() and raw.taker_side.isin(["BUY", "SELL"]).all()
    # Use integer tenths of base and hundred-thousandths of quote for sums.
    assert raw.price.str.fullmatch(r"[0-9]+\.[0-9]{1,4}").all()
    assert raw.base_amount.str.fullmatch(r"[0-9]+\.[0-9]").all()
    whole, fraction = raw.price.str.split(".", expand=True).values.T
    price = whole.astype("int64") * 10000 + pd.Series(fraction).str.ljust(4, "0").astype("int64")
    q = raw.base_amount.str.replace(".", "", regex=False).astype("int64")
    t = pd.to_datetime(raw.time_exchange, format="ISO8601")
    assert t.is_monotonic_increasing and t.eq(t.dt.floor("ms")).all()
    assert q.min() > 0 and price.min() > 0
    ms = (t - t.iloc[0].normalize()).dt.as_unit("ms").astype("int64")
    x = pd.DataFrame(dict(line=raw.index + 2, time=t, ms=ms, q=q, value=q*price,
                          taker=raw.user_taker_id.astype(int), maker=raw.user_maker_id.astype(int),
                          buy=raw.taker_side.eq("BUY"), extra=raw.duplicated()))
    x["a"] = np.minimum(x.taker, x.maker)
    x["b"] = np.maximum(x.taker, x.maker)
    x["buyer"] = np.where(x.buy, x.taker, x.maker)
    x["segment"] = x.ms.diff().gt(300000).cumsum()
    assert x.a.ne(x.b).all()
    return x


def match_counts(events):
    """Count earliest non-overlapping closes. Only the existence of an opening matters."""
    counts = {}
    previous = None
    cols = ["pair", "segment", "ms", "side", "q", "mixed"]
    for pair, segment, ms, side, size, mixed in events[cols].itertuples(index=False, name=None):
        if previous != (pair, segment) or mixed:
            previous = pair, segment
            books = {True: {}, False: {}}
            closed = -1
        if mixed or ms <= closed:
            continue
        # Exact integer range for |x-y| <= 0.01 * max(x,y).
        low, high = (99*size + 99)//100, 100*size//99
        opposite = books[not side]
        candidates = range(low, high+1) if high-low < len(opposite) else opposite
        if any(low <= k <= high and k in opposite and ms - opposite[k] <= 900000 for k in candidates):
            counts[pair] = counts.get(pair, 0) + 1
            books = {True: {}, False: {}}
            closed = ms
        else:
            books[side][size] = ms
    return counts


def screen(x):
    keys = ["a", "b"]
    x = x.assign(pair=x.groupby(keys, sort=False).ngroup())
    gross = x.groupby("a").q.sum().add(x.groupby("b").q.sum(), fill_value=0)
    p = x.groupby("pair").agg(a=("a","first"), b=("b","first"), executions=("q","size"), units=("q","sum"))
    to_a = x.q.where(x.buyer.eq(x.a), 0).groupby(x.pair).sum()
    p["base_volume"] = p.units/10
    p["reciprocity"] = 2*np.minimum(to_a, p.units-to_a)/p.units
    p["share_a"] = p.units/p.a.map(gross)
    p["share_b"] = p.units/p.b.map(gross)
    p["screen_hit"] = (p.executions >= 20) & (p.reciprocity >= .9) & (p[["share_a","share_b"]].min(axis=1) >= .3)
    # Event size includes all fills with the same timestamp, roles and taker side.
    e = x.groupby(["ms","taker","maker","buy"], sort=False).agg(
        q=("q","sum"), pair=("pair","first"), segment=("segment","first"),
        buyer=("buyer","first"), a=("a","first")).reset_index()
    e = e.sort_values(["pair","ms"], kind="stable")
    e["side"] = e.buyer.eq(e.a)
    e["mixed"] = e.groupby(["pair","ms"]).side.transform("nunique").gt(1)
    blocks = e.drop_duplicates(["pair","ms"])
    valid = ~blocks.mixed & ~blocks.groupby(["pair","segment"]).mixed.shift(fill_value=True)
    p["events"] = e.groupby("pair").size()
    p["transitions"] = valid.groupby(blocks.pair).sum()
    p["eligible"] = (p.reciprocity > 0) & (p.events >= 10) & (p.transitions >= 8)
    p["matches_15m"] = p.index.map(match_counts(e)).fillna(0).astype(int)
    p["match_share"] = 2*p.matches_15m/p.events
    p["rank"] = p.match_share.where(p.eligible).rank(ascending=False, method="min").astype("Int64")
    assert p.units.sum() == e.q.sum() == x.q.sum() and gross.sum() == 2*x.q.sum()
    assert p.match_share.between(0,1).all() and p.executions.sum() == len(x)
    return p.drop(columns="units")


def doublets(pair):
    first = pair.iloc[::2].reset_index(drop=True)
    second = pair.iloc[1::2].reset_index(drop=True)
    assert len(first) == len(second) and first.q.eq(second.q).all()
    assert first.buyer.ne(second.buyer).all() and pair.ms.is_unique
    delay = second.ms-first.ms
    gap = first.segment.ne(second.segment)
    sign = np.where(first.buyer.eq(A),1,-1)
    r = pd.DataFrame(dict(first_line=first.line, second_line=second.line,
                          first_buyer=first.buyer, second_buyer=second.buyer,
                          equal_base_size=first.q/10, lag_seconds=delay/1000,
                          crosses_gap=gap, included_15m=(~gap)&delay.le(900000),
                          quote_flow_58=sign*(second.value-first.value)/1e5))
    r["quote_flow_8240"] = -r.quote_flow_58
    assert pd.concat([r.first_line,r.second_line]).is_unique
    return r


def ledger(x, account, scope):
    sign = np.where(x.buyer.eq(account), 1, -1)
    cash = int((-sign*x.value).sum())/1e5
    turnover = int(x.value.sum())/1e5
    maker = int(x.value[x.maker==account].sum())/1e5
    phase = x.ms.drop_duplicates()%300000
    return dict(section="account", account=account, scope=scope, executions=len(x),
                base_volume=x.q.sum()/10, turnover=turnover, net_base=(sign*x.q).sum()/10,
                net_quote=cash, cash_bp=10000*cash/turnover, maker_turnover=maker,
                flat_1bp=round(cash-turnover/10000,9),
                maker_minus1_taker5=round(cash+(maker-5*(turnover-maker))/10000,9),
                within_6s=(np.minimum(phase,300000-phase)<=6000).mean())


def summarize(x,p,scenario):
    mutual = (x.a==A) & (x.b==B)
    a = p[p.eligible]
    rows = [dict(section="screen", scope="week", executions=len(x), base_volume=x.q.sum()/10,
                 turnover=x.value.sum()/1e5, accounts=pd.unique(pd.concat([x.a,x.b])).size,
                 self_trades=x.a.eq(x.b).sum(), extras=x.extra.sum(), gaps=x.segment.max(),
                 pairs=len(p), two_way=p.reciprocity.gt(0).sum(), screen_hits=p.screen_hit.sum(),
                 eligible=len(a), median_share=a.match_share.median(), p999_share=a.match_share.quantile(.999),
                 runner_up=a.match_share.nlargest(2).iloc[-1], events=p.events.sum())]
    for label,market in [("week",x),*x.groupby(x.time.dt.strftime("%Y-%m-%d"))]:
        pair = market[mutual.loc[market.index]]
        if len(pair):
            rows.append(dict(section="market", scope=label, executions=len(pair),
                             base_volume=pair.q.sum()/10, turnover=pair.value.sum()/1e5,
                             market_base=market.q.sum()/10, market_turnover=market.value.sum()/1e5,
                             base_pct=100*pair.q.sum()/market.q.sum(),
                             quote_pct=100*pair.value.sum()/market.value.sum()))
    days = x.time.dt.normalize()
    same_days = days.isin(days[mutual].unique())
    for account in [A,B]:
        owns = x.a.eq(account)|x.b.eq(account)
        for label,mask in [('mutual',mutual),('external',owns & ~mutual),('all',owns)]:
            row=ledger(x[mask],account,label)
            if label in ("mutual", "external"):
                phase = x.loc[mask & same_days, "ms"].drop_duplicates() % 300000
                hits = np.minimum(phase, 300000 - phase) <= 6000
                row.update(same_days_timestamps=len(phase),
                           same_days_hits_6s=hits.sum(), same_days_within_6s=hits.mean())
            links=p[(p.a.eq(account)|p.b.eq(account)) & (p.a.ne(A)|p.b.ne(B))]
            if label=='external':
                row.update(partners=len(links),external_matches=links.matches_15m.sum(),
                           eligible_links=links.eligible.sum())
            rows.append(row)
    return pd.DataFrame(rows).assign(scenario=scenario)


def figures(x,p,r,output):
    plt.rcParams.update({"axes.spines.top":False,"axes.spines.right":False,
                         "axes.axisbelow":True,"axes.grid":True,"grid.alpha":.18})
    def finish(name):
        plt.tight_layout()
        plt.savefig(output / (name+".png"),dpi=160,bbox_inches="tight")
        plt.close()

    fig,(left,right)=plt.subplots(1,2,figsize=(11,4))
    z=p[p.executions>=20]
    left.scatter(z.reciprocity,z[["share_a","share_b"]].min(axis=1),s=9,color=BLUE,alpha=.35)
    left.axvspan(.9,1,ymin=.5,ymax=1,color=TEAL,alpha=.12)
    left.axvline(.9,ls=":",color=TEAL)
    left.axhline(.3,ls=":",color=TEAL)
    hits=z[z.screen_hit]
    left.scatter(hits.reciprocity,hits[["share_a","share_b"]].min(axis=1),color=RED)
    left.set(xlabel="Volume reciprocity",ylabel="Smaller partner share",ylim=(0,.6),
             title="Pairs with at least 20 executions")
    leaders=p[p.eligible].nsmallest(8,"rank").sort_values("match_share")
    bars=right.barh(leaders.a.astype(str)+" / "+leaders.b.astype(str),100*leaders.match_share,
                    color=np.where(leaders.screen_hit,RED,BLUE))
    right.bar_label(bars,labels=[f"{n} events" for n in leaders.events],padding=4,fontsize=8)
    right.set(xlabel="Matched events (%)",title="Highest coverage in 15 minutes",xlim=(0,125),xticks=[0,25,50,75,100])
    finish("screen")

    pair=x[(x.a==A)&(x.b==B)]
    fig,(left,right)=plt.subplots(1,2,figsize=(11,4))
    sample=pair.head(24)
    minutes=(sample.ms-sample.ms.iloc[0])/60000
    signed=np.where(sample.buyer==A,1,-1)*sample.q/10
    left.vlines(minutes,0,signed,color=np.where(signed>0,TEAL,RED),lw=2)
    left.scatter(minutes,signed,c=np.where(signed>0,TEAL,RED),s=14)
    left.axhline(0,color=BLUE,lw=.6)
    left.set(title="First 24 mutual executions",xlabel="Minutes from first execution",ylabel="Base units bought (+) or sold (-) by 58")
    right.hist(r.lag_seconds/60,bins=np.arange(0,30.5,.5),color=BLUE)
    right.axvline(5,color=RED,ls="--",label="5 minutes")
    right.set(title="All consecutive doublets",xlabel="Time between legs (minutes)",ylabel="Doublets")
    right.legend()
    finish("timing")

    fig,axes=plt.subplots(1,2,figsize=(11,4))
    for ax,i in zip(axes,[A,B]):
        own=x[(x.a==i)|(x.b==i)]
        internal=own.a.eq(A)&own.b.eq(B)
        for label,y,color in [("Mutual",own[internal],RED),("External",own[~internal],BLUE)]:
            offset=(y.ms.drop_duplicates()+150000)%300000/1000-150
            ax.hist(offset,bins=np.arange(-150,161,10),weights=np.full(len(offset),100/len(offset)),
                    histtype="step",lw=2,label=label,color=color)
        ax.set(title=f"Account {i}",xlabel="Seconds from nearest five-minute boundary",ylabel="Share of timestamps (%)")
        ax.legend()
    finish("phase")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--input",required=True,type=Path)
    parser.add_argument("--output",type=Path,default=HERE)
    args=parser.parse_args()
    findings=args.output/"findings"
    charts=args.output/"figures"
    for folder in (findings,charts):
        folder.mkdir(parents=True,exist_ok=True)
    x=read_tape(args.input)
    results=[]
    for label,tape in [("raw",x),("deduplicated",x[~x.extra])]:
        p=screen(tape)
        results.append(summarize(tape,p,label))
        if label=="raw":
            raw_pairs=p
        else:
            reduced=p
    summary=pd.concat(results,ignore_index=True)
    summary["account"]=summary.account.astype("Int64")
    pair=x[(x.a==A)&(x.b==B)]
    r=doublets(pair)
    hit=raw_pairs[(raw_pairs.a==A)&(raw_pairs.b==B)].iloc[0]
    assert hit.matches_15m==r.included_15m.sum()
    assert np.isclose(r.quote_flow_58.sum(),ledger(pair,A,"mutual")["net_quote"])
    assert np.isclose(r.quote_flow_58.sum()-pair.value.sum()/1e9,-5.215859747,rtol=0,atol=1e-10)
    assert np.isclose(r.quote_flow_8240.sum()-pair.value.sum()/1e9,-10.564199747,rtol=0,atol=1e-10)
    keep=["a","b","executions","base_volume","reciprocity","share_a","share_b","screen_hit",
          "events","transitions","eligible","matches_15m","match_share","rank"]
    combined=raw_pairs[keep].merge(reduced[["a","b","screen_hit","match_share","rank"]],
        on=["a","b"],suffixes=("","_dedup"),validate="one_to_one")
    table=combined[combined.eligible|combined.screen_hit|combined.screen_hit_dedup].sort_values(["rank","a","b"])
    keys=["scenario","section","account","scope"]
    compact=summary.melt(id_vars=keys,var_name="metric").dropna(subset=["value"])
    compact=compact.sort_values(keys+["metric"])
    for name,data in [("pair_screening",table),("round_trips",r),("case_summary",compact)]:
        data.to_csv(findings/(name+".csv"),index=False,float_format="%.14g")
    figures(x,raw_pairs,r,charts)
    print(summary.loc[summary.section=="screen"].dropna(axis=1).to_string(index=False))
    print(summary.loc[summary.section=="account"].dropna(axis=1).to_string(index=False))
    print(table.head(3).to_string(index=False))
    print("Sequential doublets, median lag, lags within 20 s of 300 s:",
          len(r),r.lag_seconds.median(),r.lag_seconds.between(280,320).sum())
    print("Matched median lag and cash:",r.loc[r.included_15m,"lag_seconds"].median(),
          r.loc[r.included_15m,"quote_flow_58"].sum())


if __name__=="__main__":
    main()
