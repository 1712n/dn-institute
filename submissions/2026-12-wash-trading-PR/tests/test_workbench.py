"""Independent accounting, input-contract and algorithm invariants for uploaded datasets."""
import csv
import json
import tempfile
import unittest
from pathlib import Path

from surveillance.engine import DEFAULTS,ROOT,analyze,load,preview,configuration,write_csv

class WorkbenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.folder=Path(cls.temp.name)
        cls.example=ROOT/'examples/synthetic-trades.csv';cls.mapping=preview(cls.example)['mapping']
        cls.result=analyze(cls.example,cls.folder/'run',cls.mapping,{})
    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()
    def source(self,name,rows,header=None):
        path=self.folder/name
        with path.open('w',newline='',encoding='utf-8') as f:
            w=csv.writer(f);w.writerow(header or list(self.mapping));w.writerows(rows)
        return path
    def test_known_synthetic_accounting(self):
        r=self.result;q=r['manifest']['quality']
        self.assertEqual((q['input_rows'],q['valid_rows'],q['quarantined_rows']),(442,441,1))
        self.assertEqual(r['base_volume'],'7462');self.assertEqual(r['quote_notional'],'74620')
        with (self.folder/'run/accounts.csv').open(encoding='utf-8') as f:accounts={x['account']:x for x in csv.DictReader(f)}
        self.assertEqual(accounts['desk-A']['net_base'],'0')
        self.assertEqual(accounts['algo-01']['net_base'],'0')
        self.assertEqual(accounts['hedge-alpha']['net_base'],'-15')
        self.assertEqual(accounts['hedge-beta']['net_base'],'15')
        self.assertEqual(r['counts']['Self-match'],1)
        self.assertEqual(r['counts']['Group circulation'],1)
        self.assertEqual(r['counts']['Alternation'],1)
        self.assertEqual(r['counts']['Opposite-side following'],1)
    def test_allocation_capacity_and_chronology(self):
        run=self.folder/'run'
        with (run/'normalized.csv').open(encoding='utf-8') as f:source={int(r['source_row']):r for r in csv.DictReader(f)}
        from decimal import Decimal
        used={}
        with (run/'triangle-allocations.csv').open(encoding='utf-8') as f:
            cycles=list(csv.DictReader(f))
        self.assertTrue(cycles)
        for r in cycles:
            ids=[int(r[k]) for k in ['first_source_row','second_source_row','third_source_row']]
            a,b,c=[source[i] for i in ids]
            self.assertLess(a['timestamp'],b['timestamp']);self.assertLess(b['timestamp'],c['timestamp'])
            self.assertEqual((a['buyer'],b['buyer'],c['buyer']),(b['seller'],c['seller'],a['seller']))
            for i in ids:used[i]=used.get(i,Decimal(0))+Decimal(r['allocated_base'])
        for i,total in used.items():self.assertLessEqual(total,Decimal(source[i]['quantity_base']))
    def test_text_ids_dynamic_precision_and_nanoseconds(self):
        path=self.source('precision.csv',[
            ['2025-01-01T00:00:00.123456789Z','0.00000001','0.000000001','buy','00042','wallet-A'],
            ['2025-01-01T01:00:00.123456790+01:00','0.00000001','0.000000001','SELL','00042','wallet-A']])
        d,labels,quality,_=load(path,self.mapping)
        self.assertIn('00042',labels);self.assertEqual(int(d['t'][1])-int(d['t'][0]),1)
        self.assertEqual(quality['quantity_scale'],10**9)
        r=analyze(path,self.folder/'precision-run',self.mapping,{'indirect':False})
        self.assertEqual(r['quote_notional'],'0.00000000000000002')
        self.assertEqual(r['findings_total'],0)
    def test_mixed_timezones_fail_instead_of_silently_pooling(self):
        path=self.source('mixed-zone.csv',[
            ['2025-01-01T00:00:00Z','10','1','BUY','a','b'],
            ['2025-01-01T00:00:01','10','1','SELL','a','b']])
        with self.assertRaisesRegex(ValueError,'Mixed timezone'):load(path,self.mapping)
    def test_multiple_pairs_require_explicit_selection(self):
        path=self.source('pairs.csv',[
            ['2025-01-01T00:00:00','10','1','BUY','a','b','X-Y'],
            ['2025-01-01T00:00:01','20','2','SELL','a','b','Z-Y']],list(self.mapping)+['symbol'])
        with self.assertRaisesRegex(ValueError,'Multiple trading pairs'):load(path,self.mapping)
        d,_,q,_=load(path,self.mapping,pair_value='X-Y')
        self.assertEqual(len(d['t']),1);self.assertEqual(q['pair_filtered_rows'],1)
    def test_invalid_parameters_rejected(self):
        for bad in [{'horizon_seconds':0},{'reference_draws':float('nan')},{'unknown':1},{'indirect':'true'}]:
            with self.assertRaises((ValueError,OverflowError)):configuration(bad)
    def test_csv_text_escape_preserves_numeric_net(self):
        target=self.folder/'safe.csv';write_csv(target,[dict(account='=SUM(A1)',net_base='-15')],['account','net_base'])
        with target.open(encoding='utf-8') as f:r=next(csv.DictReader(f))
        self.assertEqual(r['account'],"'=SUM(A1)");self.assertEqual(r['net_base'],'-15')
    def test_no_challenge_accounts_used_in_demo(self):
        ids={a['account'] for a in self.result['accounts']}
        self.assertNotIn('58',ids);self.assertNotIn('5487',ids)
        self.assertFalse(self.result['manifest']['coverage']['indirect']['global_discovery_calibration'])
        self.assertTrue(all(f['alternative'] and f['next_step'] for f in self.result['findings']))

if __name__=='__main__':unittest.main()
