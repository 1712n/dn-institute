"""Publish the compact review tables and figures from regenerated research outputs."""
import shutil
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OMIT={'pair_features.csv','pair_conditional_reference.csv','eligible_taker_bundles.csv','account_periodicity.csv','account_features.csv','account_bot_features.csv'}

def export():
    target=ROOT/'findings';target.mkdir(exist_ok=True)
    for source,label in [('investigation','core'),('benchmark','source'),('extended','extended')]:
        dest=target/label;dest.mkdir(exist_ok=True)
        for p in (ROOT/'outputs'/source).glob('*'):
            if p.is_file() and p.suffix in {'.csv','.json'} and p.name not in OMIT:
                shutil.copyfile(p,dest/p.name)
    shutil.copyfile(ROOT/'outputs/extended/consolidated_findings.csv',target/'findings.csv')
    figures=ROOT/'docs/figures';figures.mkdir(parents=True,exist_ok=True)
    for p in (ROOT/'outputs').glob('*/figures/*.svg'):shutil.copyfile(p,figures/p.name)
    print('Exported compact findings tables and report figures; full population outputs remain reproducible.')

if __name__=='__main__':export()
