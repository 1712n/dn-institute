"""Run the same workbench engine without the web UI."""
import argparse
import json
from pathlib import Path
from .engine import preview,analyze

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('input',type=Path);p.add_argument('--out',required=True,type=Path)
    p.add_argument('--mapping',type=Path,help='JSON object mapping canonical fields to source columns')
    p.add_argument('--config',type=Path,help='JSON parameter overrides')
    p.add_argument('--pair-column',default='');p.add_argument('--pair-value',default='')
    a=p.parse_args();mapping=json.loads(a.mapping.read_text(encoding='utf-8')) if a.mapping else preview(a.input)['mapping']
    config=json.loads(a.config.read_text(encoding='utf-8')) if a.config else {}
    result=analyze(a.input,a.out,mapping,config,a.pair_column,a.pair_value,lambda *s:print(*s,flush=True))
    print(json.dumps(dict(valid_rows=result['manifest']['quality']['valid_rows'],findings=result['counts'],out=str(a.out)),indent=2))

if __name__=='__main__':main()
