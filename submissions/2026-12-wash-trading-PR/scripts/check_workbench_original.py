"""Regression checks on a completed generic-engine run of the authorized challenge CSV.

Known IDs appear only here as regression expectations, never in discovery code.
"""
import argparse
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',type=Path,default=ROOT/'data/workbench/validation-original')
    args=parser.parse_args();r=json.loads((args.run/'result.json').read_text(encoding='utf-8'))
    sha=hashlib.sha256((ROOT/'data/raw/xms-challenge-data.csv').read_bytes()).hexdigest()
    assert r['manifest']['source_sha256']==sha
    q=r['manifest']['quality'];assert (q['valid_rows'],q['account_count'],q['quarantined_rows'])==(634866,10631,0)
    assert q['identical_occurrences_beyond_first']==6696
    assert r['base_volume']=='45302999.9' and r['quote_notional']=='429234828.53669'
    group={'248','1515','1818','2935','4476','6435','6524','7375','9812','10189'}
    g=next(f for f in r['findings'] if f['detector']=='Group circulation' and set(f['accounts'])==group)
    assert g['evidence_count']==1623
    bot=[f for f in r['findings'] if f['detector']=='Alternation' and f['accounts']==['5487']]
    assert sorted(f['metrics']['bundle_count'] for f in bot)==[178,430]
    assert {f['metrics']['episode_net_base'] for f in bot}=={'0','0.3'}
    mirror=next(f for f in r['findings'] if f['detector']=='Opposite-side following' and f['accounts']==['3044','10228'])
    assert mirror['metrics']['matches']==60
    scope=r['manifest']['coverage']['indirect']
    assert scope['included_accounts']<=scope['eligible_accounts']
    assert not scope['global_discovery_calibration']
    output=dict(status='PASS',source_sha256=sha,
      checks=['634866 source executions and 10631 accounts','exact original base and quote totals',
              '6696 repeated occurrences retained','G02 rediscovered with 1623 internal fills',
              'two 5487 episodes rediscovered with 178/430 bundles','3044–10228 rediscovered with 60 opposite-side matches'],
      indirect_scope=scope,limitation='Regression compatibility, not ground-truth fraud validation. Defaults screen a subset of indirect accounts.')
    target=ROOT/'outputs/workbench/original-dataset-verification.json';target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(output,indent=2),encoding='utf-8');print(json.dumps(output,indent=2))

if __name__=='__main__':main()
