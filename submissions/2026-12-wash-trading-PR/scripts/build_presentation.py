"""Build the actual React dashboard as a read-only, verified static presentation."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from surveillance.full_investigation import SOURCE,build_result

def build(output):
    output=output.resolve()
    if not output.is_relative_to((ROOT/'data').resolve()):raise ValueError('Build inside this project data directory.')
    work=output/'snapshot';dist=output/'dist';work.mkdir(parents=True,exist_ok=True)
    result,artifacts=build_result(ROOT,work,SOURCE,'loaded_verified_local_results')
    result['manifest']['source_bytes']=SOURCE.stat().st_size
    result['manifest']['presentation']='Read-only completed research. New analysis requires the local Python service.'
    build_env=os.environ.copy();build_env['VITE_PUBLIC_PRESENTATION']='true'
    npm=shutil.which('npm.cmd') or shutil.which('npm')
    if not npm:raise RuntimeError('Install Node.js and run npm ci before building the presentation.')
    subprocess.run([npm,'run','build','--','--outDir',str(dist),'--emptyOutDir'],cwd=ROOT,env=build_env,check=True)
    target=dist/'investigation';downloads=target/'download';files=target/'artifacts'
    downloads.mkdir(parents=True,exist_ok=True);files.mkdir(parents=True,exist_ok=True)
    (target/'result.json').write_text(json.dumps(result),encoding='utf-8')
    (work/'manifest.json').write_text(json.dumps(result['manifest'],indent=2),encoding='utf-8')
    # Keep the original/normalized full source and full pair tape out of the public build.
    for p in work.iterdir():
        if p.is_file() and p.suffix in {'.csv','.json','.md'} and p.name not in {'normalized.csv','pairs.csv','result.json'}:
            shutil.copyfile(p,downloads/p.name)
    for name,path in artifacts.items():shutil.copyfile(path,files/name)
    with zipfile.ZipFile(downloads/'investigation.zip','w',zipfile.ZIP_DEFLATED) as z:
        for p in downloads.iterdir():
            if p.is_file() and p.suffix!='.zip':z.write(p,p.name)
        for name,path in artifacts.items():z.write(path,'full-investigation/'+name)
    shutil.copytree(ROOT/'website',dist/'case-study',dirs_exist_ok=True,ignore=shutil.ignore_patterns('.vercel'))
    shutil.copytree(ROOT/'website/assets',dist/'assets',dirs_exist_ok=True)
    config=json.loads((ROOT/'scripts/presentation.vercel.json').read_text(encoding='utf-8'))
    config['rewrites']=[{'source':'/downloads/:path*','destination':'/case-study/downloads/:path*'},
                        {'source':'/technical.html','destination':'/case-study/technical.html'},
                        {'source':'/trader-map.html','destination':'/case-study/trader-map.html'}]
    (dist/'vercel.json').write_text(json.dumps(config,indent=2),encoding='utf-8')
    print(json.dumps(dict(dist=str(dist),findings=result['findings_total'],research_artifacts=len(artifacts),mode='read-only verified presentation'),indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=ROOT/'data/vercel-presentation');build(p.parse_args().out)
