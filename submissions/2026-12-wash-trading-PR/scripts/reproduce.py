"""Reproduce the complete investigation from the original challenge CSV."""
import hashlib
import importlib.metadata
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from surveillance.full_investigation import SOURCE,SHA,STEPS,verify_source

def main():
    verify_source(SOURCE)
    started=time.perf_counter()
    stages=[]
    for script,label in STEPS:
        print(f'[{len(stages)+1}/{len(STEPS)}] {label}',flush=True)
        subprocess.run([sys.executable,str(ROOT/'scripts'/script)],cwd=ROOT,check=True)
        stages.append(script)
    checks={name:json.loads((ROOT/f'outputs/{folder}/verification.json').read_text(encoding='utf-8'))['status']
            for name,folder in [('core','investigation'),('source','benchmark'),('extended','extended')]}
    if set(checks.values())!={'PASS'}:raise RuntimeError('Not all research checks passed.')
    findings=ROOT/'outputs/extended/consolidated_findings.csv'
    committed=ROOT/'findings/findings.csv'
    if committed.is_file() and committed.read_bytes()!=findings.read_bytes():
        raise RuntimeError('Regenerated findings differ from the submitted findings CSV.')
    from export_findings import export
    export()
    subprocess.run([sys.executable,str(ROOT/'scripts/build_website.py')],cwd=ROOT,check=True)
    result=dict(status='PASS',source_sha256=SHA,research_stages=stages,verification=checks,
                findings_sha256=hashlib.sha256(findings.read_bytes()).hexdigest(),
                submitted_findings_match=committed.is_file(),python=sys.version.split()[0],
                dependencies={name:importlib.metadata.version(name) for name in ['numpy','networkx','matplotlib']},
                elapsed_seconds=round(time.perf_counter()-started,2),
                scope='Verifies source, reproduced research checks and findings, not ownership, intent or detector accuracy.')
    (ROOT/'outputs/reproduction.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2),flush=True)

if __name__=='__main__':main()
