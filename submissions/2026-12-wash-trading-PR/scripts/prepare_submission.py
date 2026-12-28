"""Assemble a challenge submission from the canonical public project files."""
import argparse
import shutil
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
FOLDERS=['components','docs','examples','findings','lib','public','reports','scripts','src','surveillance','tests']
FILES=['README.md','.gitignore','.gitattributes','package.json','package-lock.json','tsconfig.json','vite.config.ts','components.json','index.html','requirements-analysis.txt','requirements-presentation.txt','data/README.md']
SUFFIXES={'.py','.ts','.tsx','.css','.html','.js','.json','.csv','.md','.svg','.pdf','.txt'}

def project_files(root=ROOT):
    paths={root/name for name in FILES if (root/name).is_file()}
    for folder in FOLDERS:
        for p in (root/folder).rglob('*'):
            if p.is_file() and p.suffix in SUFFIXES and '__pycache__' not in p.parts:paths.add(p)
    return sorted(paths)

def prepare(dest,source_only=False):
    dest=dest.resolve()
    if not dest.is_relative_to((ROOT/'data').resolve()):raise ValueError('Stage inside this project data directory.')
    if dest.exists() and any(dest.iterdir()):raise ValueError('Choose an empty staging directory; existing work is not removed.')
    dest.mkdir(parents=True,exist_ok=True)
    paths=project_files()
    if source_only:paths=[p for p in paths if not p.is_relative_to(ROOT/'findings') or p.name in {'README.md','findings.csv'} and p.parent==ROOT/'findings']
    for p in paths:
        target=dest/p.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,target)
    print(f'Prepared {len(paths)} public project files in {dest}')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('destination',type=Path);parser.add_argument('--source-only',action='store_true')
    args=parser.parse_args();prepare(args.destination,args.source_only)
