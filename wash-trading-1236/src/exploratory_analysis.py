import pandas as pd


def profiles(d):
    # Two legs per execution. Integer lots retain exact offsets.
    legs = pd.concat([d.assign(account=d.lo, cp=d.hi, delta=d.signed),
                      d.assign(account=d.hi, cp=d.lo, delta=-d.signed)]).sort_index()
    legs["passive"] = legs.account == legs.maker
    legs["repeat"] = legs.duplicated(["account", "price", "lots"])
    legs["self_lots"] = legs.lots.where(legs.account == legs.cp, 0)
    g = legs.groupby("account")
    legs["gap"] = g.time.diff().dt.total_seconds()
    a = g.agg(trades=("lots","size"), gross=("lots","sum"), net=("delta","sum"),
              passive_share=("passive","mean"), repeat_share=("repeat","mean"),
              mean_gap_s=("gap","mean"), self_base=("self_lots","sum"),
              tied_share=("gap", lambda x: x.eq(0).mean()))
    a[["gross","net","self_base"]] = a[["gross","net","self_base"]]/10
    a["buy"] = (a.gross+a.net)/2
    a["sell"] = a.gross-a.buy
    a["imbalance"] = a.net/a.gross
    a["self_ratio"] = a.self_base/a.gross
    c = legs.groupby(["account","cp"]).agg(v=("lots","sum"), x=("delta","sum"))
    c["share"] = c.v/c.groupby(level=0).v.transform("sum")
    a["counterparties"] = c.groupby(level=0).size()
    a["top_share"] = c.share.groupby(level=0).max()
    a["hhi"] = c.share.pow(2).groupby(level=0).sum()
    a["reciprocal"] = (c.v-c.x.abs()).groupby(level=0).sum()/10/a.gross
    assert abs(a.gross.sum()-2*d.lots.sum()/10)<1e-6 and abs(a.net.sum())<1e-6
    return a


def bars(d, freq):
    v = d.groupby(d.time.dt.floor(freq)).agg(trades=("base","size"), base=("base","sum"),
        low=("price","min"), high=("price","max"), last=("price","last"),
        review_base=("review_base","sum"))
    v["range_bp"] = (v.high/v.low-1)*10000
    v["large_quiet"] = (v.base>=v.base.quantile(.99)) & (v.range_bp<=v.range_bp.median())
    return v
