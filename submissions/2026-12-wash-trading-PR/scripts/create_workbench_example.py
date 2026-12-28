"""Create an explicitly synthetic example with known patterns and one invalid row."""
import csv
from datetime import datetime,timedelta
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def rows():
    start=datetime(2025,1,1)
    def trade(seconds,q,side,taker,maker):
        return [(start+timedelta(seconds=seconds)).isoformat(timespec='milliseconds'),'10',str(q),side,taker,maker]
    for k in range(20):
        t=k*60
        for j,(seller,buyer) in enumerate([('desk-A','desk-B'),('desk-B','desk-C'),('desk-C','desk-A'),
                                          ('desk-A','desk-C'),('desk-C','desk-B'),('desk-B','desk-A')]):
            yield trade(t+j*2,10,'BUY',buyer,seller)
    for k in range(200):yield trade(10800+k,1,'BUY' if k%2==0 else 'SELL','algo-01','liquidity-01')
    for k in range(30):
        side='BUY' if k%2==0 else 'SELL';opposite='SELL' if side=='BUY' else 'BUY'
        yield trade(18000+k*60,50+k%2,side,'hedge-alpha','provider-A')
        yield trade(18002+k*60,50+k%2,opposite,'hedge-beta','provider-B')
        yield trade(21600+k*60,100,side,'signal-left','provider-C')
        yield trade(21601+k*60,1,side,'signal-right','provider-D')
    yield trade(25000,2,'BUY','same-account','same-account')
    yield trade(25001,'invalid','BUY','bad-row','provider-A')

def main():
    with (ROOT/'examples/synthetic-trades.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.writer(f);w.writerow(['time_exchange','price','base_amount','taker_side','user_taker_id','user_maker_id']);w.writerows(rows())
    print('Wrote explicitly synthetic example: examples/synthetic-trades.csv')

if __name__=='__main__':main()
