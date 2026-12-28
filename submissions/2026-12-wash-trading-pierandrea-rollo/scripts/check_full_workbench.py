"""Exercise the one-click full investigation and the input-format downloads through HTTP/UI."""
import csv
import io
import json
import sys
import tempfile
import threading
import urllib.request
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from surveillance.server import State,handler
from surveillance.engine import load,preview
from surveillance.full_investigation import SHA
from playwright.sync_api import sync_playwright

def main():
    out=ROOT/'outputs/workbench';out.mkdir(exist_ok=True)
    errors=[];external=[]
    with tempfile.TemporaryDirectory() as temp:
        state=State(Path(temp)/'runs');server=ThreadingHTTPServer(('127.0.0.1',0),handler(state))
        threading.Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}'
        try:
            template=urllib.request.urlopen(url+'/samples/trades-template.csv').read().decode('utf-8')
            rows=list(csv.DictReader(io.StringIO(template)));assert len(rows)==6
            path=Path(temp)/'downloaded-template.csv';path.write_text(template,encoding='utf-8')
            data,_,quality,invalid=load(path,preview(path)['mapping']);assert len(data['t'])==6 and not invalid
            assert quality['timezone'].startswith('UTC')
            with sync_playwright() as p:
                browser=p.chromium.launch(headless=True)
                page=browser.new_page(viewport={'width':1440,'height':1050},reduced_motion='reduce')
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.on('request',lambda r:external.append(r.url) if r.url.startswith(('http:','https:')) and not r.url.startswith(url+'/') else None)
                page.goto(url);page.wait_for_function('()=>document.getElementById("connection").textContent === "Local session ready"')
                assert page.locator('#repository-example').is_enabled()
                assert page.locator('#input-format-preview tbody tr').count()==5
                page.screenshot(path=str(out/'full-start-desktop.png'),full_page=True)
                page.click('[data-view="about"]')
                assert page.locator('#view-about').is_visible()
                assert 'Pierandrea Rollo' in page.locator('#about-me h2').first.inner_text()
                assert page.locator('#about-me a[href="https://pierandrea.io"]').count()==2
                assert page.locator('#about-me a[href="mailto:pierandrearollo@proton.me"]').count()==1
                assert page.locator('#about-me a[href="https://www.linkedin.com/in/pierandrearollo"]').count()==1
                assert page.locator('#run').count()==0
                page.screenshot(path=str(out/'about-desktop.png'),full_page=True)
                for width in [375,320]:
                    page.set_viewport_size({'width':width,'height':850})
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
                page.screenshot(path=str(out/'about-mobile.png'),full_page=True)
                page.set_viewport_size({'width':1440,'height':1050})
                page.click('[data-view="data"]')
                with page.expect_download() as event:page.locator('a[href="/samples/trades-template.csv"]').first.click()
                assert Path(event.value.path()).read_text(encoding='utf-8').startswith('time_exchange,price,base_amount')
                page.click('#repository-example')
                page.wait_for_function('()=>!workbenchDiagnostics().busy && workbenchDiagnostics().findings===13',timeout=180000)
                assert page.locator('#assignment-answers article').count()==3
                answers=page.locator('#assignment-answers').inner_text()
                assert 'Yes. A group of 10 accounts' in answers
                assert 'G02' not in answers
                assert 'FIFO' not in answers
                assert 'Account IDs: 248' in answers
                assert 'whether they intended to mislead the market' in answers
                assert page.locator('.tr-priority-item').count()==5
                assert 'check the source data first' in answers.lower()
                assert 'Recommended action:' in answers

                assert 'Previously completed investigation opened' in page.locator('.tr-full-status').inner_text()
                assert '910' in page.locator('#run-stats').inner_text()
                assert 'Repeat the full investigation' in page.locator('#run').inner_text()
                page.screenshot(path=str(out/'full-review-desktop.png'),full_page=True)
                page.locator('#assignment-answers .tr-priority-item').nth(2).get_by_role('button').click()
                assert '3044' in page.locator('#finding-detail h3').inner_text()
                assert 'what we still do not know' in page.locator('#finding-detail').inner_text().lower()
                page.click('[data-view="methods"]')
                assert page.locator('.tr-full-methods>div').count()==8
                assert page.locator('#min-pair').count()==0
                page.locator('summary').filter(has_text='Technical details: the 20 steps').click()
                assert page.locator('.tr-stage').count()==20
                page.click('[data-view="export"]')
                assert page.locator('#full-artifacts').is_visible()
                rid=page.evaluate('workbenchDiagnostics().runId')
                manifest=json.load(urllib.request.urlopen(url+f'/api/runs/{rid}/download/manifest.json'))
                assert manifest['profile']=='full_investigation' and manifest['source_sha256']==SHA
                indirect=manifest['coverage']['indirect']
                assert indirect['included_accounts']==910 and indirect['global_reference_runs']==39 and indirect['reference_draws']==99
                assert all(x['status']=='PASS' for x in manifest['coverage']['verification'].values())
                assert len(manifest['artifact_sha256'])>=60
                bundle=Path(temp)/'full.zip';urllib.request.urlretrieve(url+f'/api/runs/{rid}/download/investigation.zip',bundle)
                with zipfile.ZipFile(bundle) as z:
                    assert 'full-investigation/extended--global_flow_full_scan_null.csv' in z.namelist()
                    assert 'full-investigation/core--component_threshold_sensitivity.csv' in z.namelist()
                    assert 'full-investigation/extended-report.md' in z.namelist()
                page.click('[data-view="review"]')
                for width in [375,320]:
                    page.set_viewport_size({'width':width,'height':850})
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
                page.screenshot(path=str(out/'full-review-mobile.png'),full_page=True)
                page.goto(url+'/case-study/index.html')
                assert 'Some trading deserves a closer look' in page.locator('h1').inner_text()
                assert page.locator('#cases article').count()==5
                assert page.locator('article').count()==13
                assert 'Pierandrea Rollo' in page.locator('#about h2').inner_text()
                assert 'G02' not in page.locator('#answer').inner_text()
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                page.screenshot(path=str(out/'reader-mobile.png'),full_page=True)
                page.set_viewport_size({'width':1440,'height':1050})
                page.screenshot(path=str(out/'reader-desktop.png'),full_page=True)
                page.goto(url+f'/api/runs/{rid}/artifacts/account-map.html#group=G02')
                page.wait_for_function('typeof traderMapDiagnostics === "function"')
                assert page.evaluate('traderMapDiagnostics().visibleAccounts')==10
                assert page.locator('#map-title').inner_text()=='10 accounts - main group to review'
                assert 'Total trade value' in page.locator('#metric').inner_text()
                assert not errors,errors;assert not external,external
                browser.close()
        finally:server.shutdown();server.server_close();state.pool.shutdown(wait=True)
    result=dict(status='PASS',checks=['one-click repository full investigation','13 original consolidated findings, not quick-screen cases',
      'three plain-language challenge answers and five explained priorities','author profile and sourced contact links on desktop and mobile','910/910 eligible accounts and 39 global reference runs','20 complete stages and three PASS audits',
      'source checksum and artifact hashes','full evidence ZIP includes sensitivity and global controls','downloadable valid canonical CSV and preview',
      'dataset-specific full methods distinct from generic screening','plain-language reader site and completed-run account map','320px and 375px layouts','no external runtime requests','no JavaScript errors'],
      execution_mode='Loaded verified completed local results; fresh recomputation validated separately')
    (out/'full-verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result,indent=2))

if __name__=='__main__':main()
