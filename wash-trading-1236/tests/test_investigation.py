import csv
from decimal import Decimal
from pathlib import Path
import re
import unittest
import pandas as pd
from PIL import Image
from src.network_analysis import screen, pairs
from src.main import ROOT


def load(name):
    return pd.read_csv(ROOT/"findings"/(name+".csv"))


class Surveillance(unittest.TestCase):
    def test_source_reconciliation(self):
        z = load("suspicious_transactions").set_index("csv_line")
        a = load("suspicious_accounts")
        summary = load("investigation_summary").set_index("scope")
        members = set(a.account[a.risk=="Medium"])
        high = set(a.account[a.risk=="High"])
        self.assertEqual(high,{58,8240})
        lines = set(z.index)
        outside = set(z.outside_line.dropna().astype(int))
        refs = {}
        base = quote = Decimal(0)
        selected = set()
        path = ROOT.parent/"xms-challenge-data.csv"
        with path.open() as f:
            for line,row in enumerate(csv.DictReader(f),2):
                size = Decimal(row["base_amount"])
                price = Decimal(row["price"])
                base += size
                quote += size*price
                t,m = int(row["user_taker_id"]),int(row["user_maker_id"])
                self.assertNotEqual(t,m)
                if {t,m} <= members or {t,m} == high:
                    selected.add(line)
                if line in outside:
                    self.assertFalse({t,m}&high)
                    refs[line] = (pd.Timestamp(row["time_exchange"]),float(price),row["taker_side"])
                if line in lines:
                    v = z.loc[line]
                    self.assertEqual((v.buyer,v.seller),(t,m) if row["taker_side"]=="BUY" else (m,t))
                    self.assertEqual((v.base,v.price,pd.Timestamp(v.time)),(float(size),float(price),pd.Timestamp(row["time_exchange"])))
        self.assertEqual(lines,selected)
        self.assertTrue(z.index.is_unique)
        for v in z.dropna(subset=["outside_line"]).itertuples():
            self.assertEqual(refs[v.outside_line],(pd.Timestamp(v.time),v.price,v.side))
        self.assertEqual(line-1,summary.loc["market","rows"])
        self.assertAlmostEqual(float(base),summary.loc["market","base"])
        self.assertAlmostEqual(float(quote),summary.loc["market","quote"],places=5)
        for freq in ["h","5min"]:
            bars = load("market_"+freq)
            self.assertAlmostEqual(bars.base.sum(),float(base))
            self.assertAlmostEqual(bars.review_base.sum(),z.base.sum())

    def test_blocks(self):
        d = pd.DataFrame(dict(lo=[1]*4,hi=[2]*4,lots=[2,2,3,3],signed=[2,-2,3,-3],
                              price=[1]*4,time=[1,2,3,4]))
        a = pd.DataFrame(dict(gross=[1,1]),index=[1,2])
        self.assertEqual(len(screen(pairs(d,a),minimum=4)),1)
        d.loc[1,"time"]=1
        self.assertEqual(pairs(d,a).coverage.iloc[0],.5)
        d.loc[3,"signed"]=3
        self.assertEqual(pairs(d,a).rounds.iloc[0],0)

    def test_review_and_loops(self):
        z = load("suspicious_transactions").set_index("csv_line")
        a = load("account_metrics")
        self.assertEqual(a.risk.value_counts().to_dict(),{"Low":10619,"High":2,"Medium":10})
        self.assertAlmostEqual(a.review_base.sum(),2*z.base.sum())
        self.assertAlmostEqual(load("suspicious_account_pairs").gross.sum(),z.base.sum())
        self.assertEqual(len(z),2097)
        self.assertEqual(z.exact.sum(),474)
        self.assertEqual(load("clock_slots").present.sum(),474)
        loops = load("loop_detail")
        for r in loops.itertuples():
            u,v,w = [z.loc[i] for i in (r.line1,r.line2,r.line3)]
            self.assertEqual((u.buyer,v.buyer,w.buyer),(v.seller,w.seller,u.seller))
            self.assertLess(u.time,v.time)
            self.assertLess(v.time,w.time)
        for sec in [60,300,900]:
            self.assertEqual((loops.seconds<=sec).sum(),load("cycles").iloc[0][f"s{sec}"])

    def test_report_tables(self):
        md = (ROOT/"REPORT.md").read_text(encoding="utf8").replace("−","-").replace(",","")
        for v in load("suspicious_accounts").itertuples():
            line = f"| {v.account} | {v.gross:.1f} | {v.net:+.1f} | {v.review_net:+.1f} | {v.score:.2f} |"
            self.assertIn(line.replace("+0.0 |","0 |"), md)
        totals = load("investigation_summary").set_index("scope")
        for v in totals.loc[["pair","network","union"]].itertuples():
            self.assertIn(f"| {v.rows} | {v.base:.1f} | {v.quote:.2f} | {v.base_share:.4%} |",md)
        for sec in [60,300,900]:
            h = load("cycles")[f"s{sec}"]
            local = load("cycles_local")[f"s{sec}"]
            tail = (local>=local.iloc[0]).mean()
            self.assertIn(f"| {sec} seconds | {h.iloc[0]} | {h.iloc[1:].mean():.2f} | {local.iloc[1:].mean():.2f} | {tail:.3f} |",md)
        self.assertIn(totals.loc["market","sha256"],(ROOT/"README.md").read_text(encoding="utf8"))

    def test_publication(self):
        for file in ["README.md","REPORT.md"]:
            md = (ROOT/file).read_text(encoding="utf8")
            for link in re.findall(r"\]\(([^)]+)\)",md):
                if not link.startswith("https://"):
                    self.assertTrue((ROOT/link).is_file(),link)
        for name in ["market","clock","network"]:
            with Image.open(ROOT/"figures"/(name+".png")) as img:
                self.assertEqual(img.size,(1600,940))
                img.verify()
