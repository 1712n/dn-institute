import numpy as np


def score(a, z):
    a = a.copy()
    for col in ["review_trades","review_base","review_net","exact_legs"]:
        a[col] = 0.0
    for key,sign in [("lo",1),("hi",-1)]:
        g = z.groupby(key)
        for col,metric in [("review_trades",g.size()), ("review_base",g.lots.sum()/10),
                           ("review_net",sign*g.signed.sum()/10), ("exact_legs",g.exact.sum())]:
            a.loc[metric.index,col] += metric.values
    a["exposure"] = a.review_base/a.gross
    a["offset"] = (1-a.review_net.abs()/a.review_base).fillna(0)
    a["exact_share"] = (a.exact_legs/a.review_trades).fillna(0)
    a["score"] = (40*a.exposure+20*a.offset+40*a.exact_share).round(2)
    a["risk"] = np.select([a.score>=70,a.score>=35],["High","Medium"],"Low")
    return a.sort_values("score",ascending=False)
