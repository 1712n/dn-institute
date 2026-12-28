"""Local-only workbench. Run: python -m surveillance.server --port 8766."""
import argparse
import csv
import json
import mimetypes
import secrets
import threading
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from .engine import ROOT, DEFAULTS, FIELDS, preview, analyze
from . import full_investigation as full

MAX_BYTES=100*1024*1024
EXAMPLES=ROOT/'examples'
FRONTEND=ROOT/'frontend-dist'
STORE=ROOT/'data/workbench'

class State:
    def __init__(self,store=STORE):
        self.store=store;store.mkdir(parents=True,exist_ok=True)
        self.uploads={};self.runs={};self.artifacts={};self.lock=threading.Lock()
        self.pool=ThreadPoolExecutor(max_workers=1);self.token=secrets.token_urlsafe(32)

    def start(self,upload_id,request):
        if upload_id not in self.uploads:raise ValueError('Upload not found. Please select the file again.')
        with self.lock:
            if sum(r['state'] in ['queued','running'] for r in self.runs.values())>=3:
                raise ValueError('Three runs are already queued. Wait for one to finish.')
            rid=uuid.uuid4().hex
            self.runs[rid]=dict(id=rid,upload_id=upload_id,state='queued',step='Queued',percent=0,message='Waiting for the local worker.')
        upload=self.uploads[upload_id];out=self.store/rid
        def work():
            def progress(step,percent,message):
                with self.lock:self.runs[rid].update(state='running',step=step,percent=percent,message=message)
            try:
                artifacts={}
                if request.get('profile')=='full_investigation':
                    full.verify_source(upload['path'])
                    if request.get('refresh'):
                        root,stages=full.rerun(upload['path'],out/'pipeline',progress)
                        mode='recomputed_all_controls'
                    else:
                        root,stages=full.completed_root(),None;mode='loaded_verified_local_results'
                        progress('Load full investigation',10,'Load the completed local investigation; verify the original source and all controls.')
                    result,artifacts=full.build_result(root,out,upload['path'],mode,stages,progress)
                else:
                    result=analyze(upload['path'],out,request.get('mapping',{}),request.get('configuration',{}),
                                   request.get('pair_column',''),request.get('pair_value',''),progress)
                with zipfile.ZipFile(out/'investigation.zip','w',zipfile.ZIP_DEFLATED) as archive:
                    for f in out.iterdir():
                        if f.is_file() and f.suffix in ['.csv','.json','.md']:archive.write(f,f.name)
                    for name,path in artifacts.items():archive.write(path,'full-investigation/'+name)
                if artifacts and request.get('refresh'):full.remember_completed(root)
                with self.lock:
                    self.artifacts[rid]=artifacts
                    self.runs[rid].update(state='complete',percent=100,step='Complete',message='Full evidence and exports ready.' if artifacts else 'Evidence and exports ready.')
            except Exception as e:
                with self.lock:self.runs[rid].update(state='failed',step='Run stopped',message=str(e),percent=0)
        self.pool.submit(work)
        return rid

def handler(state):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def origin(self):return f'http://{self.headers.get("Host","")}'
        def valid_host(self):
            return self.headers.get('Host') in [f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}']
        def send(self,code,body,kind='application/json',download=None):
            if kind=='application/json' and not isinstance(body,bytes):body=json.dumps(body,allow_nan=False).encode()
            self.send_response(code);self.send_header('Content-Type',kind)
            self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Referrer-Policy','no-referrer')
            if download:self.send_header('Content-Disposition',f'attachment; filename="{download}"')
            if kind=='text/html':self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            self.end_headers()
            try:self.wfile.write(body)
            except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):pass
        def file(self,path,base,download=False):
            target=path.resolve()
            if not target.is_relative_to(base.resolve()) or not target.is_file():return self.send(404,dict(error='File not found.'))
            kind=mimetypes.guess_type(target.name)[0] or 'application/octet-stream'
            # The case study embeds its standalone scripts; the application uses external JS.
            if base==ROOT/'website' and kind=='text/html':kind='text/html; charset=utf-8'
            self.send(200,target.read_bytes(),kind,download=target.name if download else None)
        def do_GET(self):
            if not self.valid_host():return self.send(403,dict(error='Local host required.'))
            path=unquote(urlparse(self.path).path)
            if path=='/api/config':return self.send(200,dict(token=state.token,defaults=DEFAULTS,fields=FIELDS,max_upload_bytes=MAX_BYTES,
              examples=dict(repository=full.descriptor()),input_format=dict(columns=list(FIELDS),sample=preview(EXAMPLES/'trades-template.csv')['sample'],
                fields=list(csv.DictReader((EXAMPLES/'column-guide.csv').read_text(encoding='utf-8').splitlines())))))
            if path.startswith('/api/runs/'):
                parts=path.strip('/').split('/');rid=parts[2] if len(parts)>2 else ''
                with state.lock:run=state.runs.get(rid);run=dict(run) if run else None
                if run is None:return self.send(404,dict(error='Run not found.'))
                if len(parts)==3:
                    run.pop('result',None);return self.send(200,run)
                if parts[3]=='result' and len(parts)==4:
                    if run['state']!='complete':return self.send(409,dict(error='This run is not complete.'))
                    return self.file(state.store/rid/'result.json',state.store/rid)
                if parts[3]=='download' and len(parts)==5:
                    allowed={'investigation.zip','manifest.json','findings.csv','evidence.csv','normalized.csv','quarantine.csv','report.md','accounts.csv','pairs.csv','sensitivity.csv','bilateral-allocations.csv','triangle-allocations.csv','relationships.csv','outside-witnesses.csv'}
                    if run['state']!='complete' or parts[4] not in allowed:return self.send(404,dict(error='Download not available.'))
                    return self.file(state.store/rid/parts[4],state.store/rid,True)
                if parts[3]=='artifacts' and len(parts)==5:
                    target=state.artifacts.get(rid,{}).get(parts[4])
                    if run['state']!='complete' or target is None:return self.send(404,dict(error='Artifact unavailable.'))
                    if parts[4]=='account-map.html':return self.send(200,target.read_bytes(),'text/html; charset=utf-8')
                    return self.file(target,target.parent,target.suffix!='.svg')
                return self.send(404,dict(error='Route not found.'))
            if path.startswith('/case-study/'):
                return self.file(ROOT/'website'/(path[len('/case-study/'):] or 'index.html'),ROOT/'website')
            if path=='/':
                if not (FRONTEND/'index.html').is_file():
                    return self.send(503,b'<h1>Build the dashboard first</h1><p>Run npm ci and npm run build, then refresh this page.</p>','text/html; charset=utf-8')
                return self.file(FRONTEND/'index.html',FRONTEND)
            if path.startswith('/assets/') or path=='/mark.svg':
                return self.file(FRONTEND/path[1:],FRONTEND)
            if path=='/example.csv':return self.file(EXAMPLES/'synthetic-trades.csv',EXAMPLES)
            if path.startswith('/samples/'):
                name=path[len('/samples/'):]
                if name not in ['trades-template.csv','trades-template-empty.csv','column-guide.csv','data-format.md']:
                    return self.send(404,dict(error='Unknown sample.'))
                return self.file(EXAMPLES/name,EXAMPLES,True)
            return self.send(404,dict(error='Route not found.'))
        def do_POST(self):
            if not self.valid_host() or self.headers.get('X-Workbench-Token')!=state.token:
                return self.send(403,dict(error='Local session token required. Reload the workbench.'))
            if self.headers.get('Origin') not in [None,self.origin()]:
                return self.send(403,dict(error='Cross-origin requests are not allowed.'))
            path=urlparse(self.path).path
            try:
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=MAX_BYTES:raise ValueError('Choose a nonempty CSV up to 100 MB.')
                if path=='/api/uploads':
                    uid=uuid.uuid4().hex;folder=state.store/uid;folder.mkdir()
                    target=folder/'input.csv';remaining=length
                    with target.open('wb') as f:
                        while remaining:
                            chunk=self.rfile.read(min(1024*1024,remaining))
                            if not chunk:raise ValueError('Upload interrupted.')
                            f.write(chunk);remaining-=len(chunk)
                    info=preview(target);state.uploads[uid]=dict(path=target,preview=info)
                    return self.send(201,dict(id=uid,**info))
                if length>65536:raise ValueError('Configuration request is too large.')
                request=json.loads(self.rfile.read(length))
                if path in ['/api/examples/repository','/api/examples/synthetic']:
                    repository=path.endswith('/repository');source=full.SOURCE if repository else EXAMPLES/'synthetic-trades.csv'
                    if repository:full.verify_source(source)
                    info=preview(source);uid=uuid.uuid4().hex
                    state.uploads[uid]=dict(path=source,preview=info)
                    profile='full_investigation' if repository else 'screening'
                    rid=state.start(uid,dict(mapping=info['mapping'],configuration=DEFAULTS,profile=profile,refresh=bool(request.get('refresh',False))))
                    return self.send(202,dict(upload=dict(id=uid,filename=source.name if repository else 'synthetic-example.csv',**info),run_id=rid,profile=profile))
                if path=='/api/runs':
                    rid=state.start(request.get('upload_id'),request);return self.send(202,dict(id=rid))
                return self.send(404,dict(error='Route not found.'))
            except (ValueError,UnicodeError,TypeError,csv.Error) as e:
                return self.send(400,dict(error=str(e)))
    return Handler

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--port',type=int,default=8766)
    args=parser.parse_args();state=State()
    server=ThreadingHTTPServer(('127.0.0.1',args.port),handler(state))
    print(f'Local investigation workbench: http://127.0.0.1:{server.server_port}',flush=True)
    print('Files stay on this computer. Run artifacts: '+str(state.store),flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close();state.pool.shutdown(wait=False)

if __name__=='__main__':main()
