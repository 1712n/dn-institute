"""Package the canonical project without inputs, caches or private delivery material."""
from pathlib import Path
import zipfile
from prepare_submission import project_files

ROOT=Path(__file__).resolve().parents[1]

def main():
    target=ROOT/'outputs/trade-review-workbench.zip';target.parent.mkdir(exist_ok=True)
    paths=project_files()
    for folder in ['frontend-dist','website']:
        paths.extend(p for p in (ROOT/folder).rglob('*') if p.is_file() and '.vercel' not in p.parts)
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as archive:
        for p in sorted(set(paths)):archive.write(p,Path('trade-review')/p.relative_to(ROOT))
        assert not any('/.local/' in n or '__pycache__' in n or n.endswith('.eml') for n in archive.namelist())
    print(f'Packaged {len(set(paths))} files: {target} ({target.stat().st_size:,} bytes)')

if __name__=='__main__':main()
