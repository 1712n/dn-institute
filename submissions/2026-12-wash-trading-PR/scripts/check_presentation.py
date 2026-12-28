"""Check the read-only dashboard without a Python analysis API, locally or after deployment."""
import argparse
import functools
import json
import threading
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]

def main(url=None):
    server=None
    if not url:
        class Static(SimpleHTTPRequestHandler):
            def log_message(self,*args):pass
        handler=functools.partial(Static,directory=str(ROOT/'data/vercel-presentation/dist'))
        server=ThreadingHTTPServer(('127.0.0.1',0),handler)
        threading.Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}'
    url=url.rstrip('/');errors=[];api=[];outside=[];out=ROOT/'outputs/workbench';out.mkdir(exist_ok=True)
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            page=browser.new_page(viewport={'width':1440,'height':1050},reduced_motion='reduce')
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.on('request',lambda request:api.append(request.url) if '/api/' in urlsplit(request.url).path else None)
            page.on('request',lambda request:outside.append(request.url) if request.url.startswith(('https:','http:')) and not request.url.startswith(url+'/') else None)
            page.goto(url);page.wait_for_function('()=>typeof workbenchDiagnostics === "function" && workbenchDiagnostics().findings===13')
            assert page.locator('#view-review').is_visible()
            assert page.locator('#assignment-answers article').count()==3
            assert '634,866' in page.locator('#run-stats').inner_text()
            assert page.locator('#run').count()==0
            assert 'Verified investigation' in page.locator('#connection').inner_text()
            page.screenshot(path=str(out/'public-dashboard-desktop.png'),full_page=True)
            page.locator('#assignment-answers .tr-priority-item').nth(2).get_by_role('button').click()
            assert '3044' in page.locator('#finding-detail h3').inner_text()
            page.click('[data-view="export"]')
            assert page.locator('#exports a[href*="normalized.csv"]').count()==0
            with page.expect_download() as event:page.locator('#exports a').first.click()
            assert Path(event.value.path()).stat().st_size>100000
            page.click('[data-view="data"]');assert page.locator('#dropzone').count()==0
            assert page.locator('#quality').is_visible()
            page.click('[data-view="about"]');assert 'Pierandrea Rollo' in page.locator('#about-me').inner_text()
            for view in ['data','methods','review','export','about']:
                page.click(f'[data-view="{view}"]')
                for width in [375,320]:
                    page.set_viewport_size({'width':width,'height':850})
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(view,width)
            page.screenshot(path=str(out/'public-about-mobile.png'),full_page=True)
            response=page.request.get(url+'/case-study/downloads/investigation-report.pdf')
            assert response.ok and response.body().startswith(b'%PDF')
            response=page.request.get(url+'/investigation/download/findings.csv')
            assert response.ok and len(response.text().splitlines())==14
            snapshot=page.request.get(url+'/investigation/result.json').json()
            assert snapshot['manifest']['source_sha256']=='4de240c561fbc8c87d929693bb0c2d849a7a4dc10607b1103d2ba1c05d2f4414'
            assert len(snapshot['full']['artifacts'])>=60
            assert not errors,errors;assert not api,api;assert not outside,outside
            browser.close()
    finally:
        if server:server.shutdown();server.server_close()
    result=dict(status='PASS',url=url,checks=['actual React dashboard without analysis API','13 original findings and three direct answers','registered evidence artifacts and original source checksum','no upload or recomputation claim','evidence bundle and PDF downloads','all five pages at 320 and 375 pixels','no JavaScript errors or external runtime requests'])
    (out/'presentation-verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--url');main(p.parse_args().url)
