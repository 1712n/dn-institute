"""End-to-end local HTTP/browser checks with a synthetic uploaded dataset."""
import csv
import json
import sys
import tempfile
import threading
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from http.server import ThreadingHTTPServer

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from surveillance.server import State,handler
from playwright.sync_api import sync_playwright

def main():
    out=ROOT/'outputs/workbench';out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        folder=Path(temp);state=State(folder/'store')
        server=ThreadingHTTPServer(('127.0.0.1',0),handler(state))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        url=f'http://127.0.0.1:{server.server_port}'
        source=(ROOT/'examples/synthetic-trades.csv').read_text(encoding='utf-8').replace('time_exchange,','Executed time,',1)
        source=source.replace('same-account','<img src=x onerror=alert(1)>')
        uploaded=folder/'renamed-upload.csv';uploaded.write_text(source,encoding='utf-8')
        errors=[];external=[]
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(headless=True)
                page=browser.new_page(viewport={'width':1440,'height':1050},reduced_motion='reduce')
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.on('request',lambda r:external.append(r.url) if r.url.startswith(('http:','https:')) and not r.url.startswith(url+'/') else None)
                page.goto(url);page.wait_for_function('()=>document.getElementById("connection").textContent === "Local session ready"')
                assert page.locator('html').get_attribute('lang')=='en'
                assert page.locator('.tr-dock').count()==1
                assert 'Orders' not in page.locator('body').inner_text()
                assert page.locator('#file-status').inner_text()=='No file selected'
                page.screenshot(path=str(out/'upload-desktop.png'),full_page=True)
                page.set_input_files('#file',str(uploaded));page.wait_for_function('()=>workbenchDiagnostics().uploaded')
                assert page.locator('#map-time_exchange').input_value()==''
                page.select_option('#map-time_exchange','Executed time')
                page.click('#configure');assert page.locator('#view-methods').is_visible()
                page.screenshot(path=str(out/'methods-desktop.png'),full_page=True)
                page.click('#run')
                page.wait_for_function('()=>!workbenchDiagnostics().busy && workbenchDiagnostics().findings !== null',timeout=60000)
                assert page.locator('#error').is_hidden(),page.locator('#error').inner_text()
                assert page.locator('#view-review').is_visible()
                assert page.locator('#run-stats').inner_text().find('441')>=0
                assert page.locator('#network circle').count()>0
                assert page.locator('img').count()==0  # Uploaded account markup is text, never executed.
                page.select_option('#detector-filter','Alternation')
                assert page.locator('#findings-table tr').count()==1
                page.locator('#findings-table tr').first.click()
                assert 'algo-01' in page.locator('#finding-detail h3').inner_text()
                page.locator('#finding-detail summary').filter(has_text='Original trades').click()
                assert page.locator('#finding-detail tbody tr').count()==30
                page.screenshot(path=str(out/'review-desktop.png'),full_page=True)
                for width in [375,320]:
                    page.set_viewport_size({'width':width,'height':850})
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),width
                page.screenshot(path=str(out/'review-mobile.png'),full_page=True)
                old=page.evaluate('workbenchDiagnostics().runId')
                page.click('[data-view="methods"]');page.fill('#horizon','60');page.click('#run')
                page.wait_for_function('(old)=>workbenchDiagnostics().runId!==old && !workbenchDiagnostics().busy',arg=old,timeout=60000)
                assert 'Time allowed for a reversal' in page.locator('#comparison').inner_text()
                page.click('[data-view="export"]')
                with page.expect_download() as event:
                    page.locator('#exports a').first.click()
                package=event.value.path()
                with zipfile.ZipFile(package) as z:
                    manifest=json.loads(z.read('manifest.json'))
                    assert manifest['configuration']['horizon_seconds']==60
                    assert manifest['quality']['quarantined_rows']==1
                    assert 'triangle-allocations.csv' in z.namelist()
                assert not errors,errors;assert not external,external
                browser.close()
            for headers in [{},{'X-Workbench-Token':state.token,'Origin':'https://unrelated.example'}]:
                request=urllib.request.Request(url+'/api/runs',data=b'{}',headers=headers,method='POST')
                try:urllib.request.urlopen(request);raise AssertionError('Unauthorized request accepted')
                except urllib.error.HTTPError as e:assert e.code==403
            try:urllib.request.urlopen(url+'/case-study/../../data/raw/xms-challenge-data.csv');raise AssertionError('Traversal accepted')
            except urllib.error.HTTPError as e:assert e.code==404
        finally:
            server.shutdown();server.server_close();state.pool.shutdown(wait=True)
    result=dict(status='PASS',checks=['white English dashboard','real CSV upload with renamed timestamp mapping',
        'validation and quarantine','configurable methods','source-row evidence previews','case network',
        'parameter rerun and comparison','ZIP manifest and evidence download','320px and 375px layouts',
        'uploaded account markup is escaped','session token and Origin protection','no path traversal',
        'no external runtime requests','no JavaScript errors'],limitation='UI and implementation checks, not misconduct calibration')
    (out/'verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result,indent=2))

if __name__=='__main__':main()
