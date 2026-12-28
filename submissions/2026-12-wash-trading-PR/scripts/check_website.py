"""Optional Playwright checks of the offline investigation website and map deep links."""
import json
import re
from pathlib import Path
from urllib.parse import unquote,urlparse

from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
SITE=ROOT/'website'
OUT=ROOT/'outputs/website'


def main():
    OUT.mkdir(exist_ok=True)
    errors,external=[],[]
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        page=browser.new_page(viewport={'width':1440,'height':1100})
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('request',lambda r:external.append(r.url) if r.url.startswith(('http:','https:')) else None)
        page.goto((SITE/'index.html').as_uri())
        assert 'Some trading deserves a closer look' in page.locator('h1').inner_text()
        assert page.locator('#cases article').count()==5
        assert 'Pierandrea Rollo' in page.locator('#about h2').inner_text()
        assert page.locator('#about a[href="https://pierandrea.io"]').count()==2
        for width in [1440,375,320]:
            page.set_viewport_size({'width':width,'height':1000})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.set_viewport_size({'width':1440,'height':1100})
        page.screenshot(path=str(OUT/'reader-desktop.png'),full_page=True)
        # The interactive technical archive remains a separate, explicit deep dive.
        page.goto((SITE/'technical.html').as_uri())
        page.wait_for_function('typeof findingsSiteDiagnostics === "function"')
        initial=page.evaluate('findingsSiteDiagnostics()')
        assert initial['evidenceTotal']==2299
        assert page.locator('#confronto,#peer-select,#inventory-table').count()==0
        assert page.evaluate('!("inventory" in JSON.parse(document.getElementById("site-data").textContent))')
        assert not (SITE/'downloads/comparison.md').exists()
        assert not (SITE/'downloads/review-inventory.json').exists()
        assert page.locator('html').get_attribute('lang')=='en'
        assert 'Potential wash trading.' in page.locator('h1').inner_text()
        page.locator('[data-open-case="WT02"]').click()
        assert page.locator('#tab-WT02').get_attribute('aria-selected')=='true'
        page.locator('#tab-WT01').click()
        assert page.locator('#anchor-table tr').count()==4
        assert page.locator('#network circle').count()==10
        assert page.locator('#network line').count()==45
        assert page.locator('#extended-offsets tr').count()==4
        assert page.locator('#mirror-count').inner_text()=='60'
        assert 'Seven also exceed' in page.locator('#extended-screen').text_content()
        assert page.locator('#extended-evidence tr').count()==10
        page.locator('#extended-matches > summary').click()
        assert '60 matches' in page.locator('#extended-evidence-count').inner_text()
        first_match=page.locator('#extended-evidence tr').first.inner_text()
        page.click('#extended-next')
        assert page.locator('#extended-evidence tr').first.inner_text()!=first_match
        page.select_option('#extended-relation','C069')
        assert '95 matches' in page.locator('#extended-evidence-count').inner_text()
        page.select_option('#extended-relation','C146')
        assert '90 matches' in page.locator('#extended-evidence-count').inner_text()
        page.evaluate('document.querySelectorAll("details").forEach(e=>e.open=true)')
        english_copy=page.locator('body').evaluate('(e)=>{const c=e.cloneNode(true);c.querySelectorAll("script,style").forEach(n=>n.remove());return c.textContent}')
        assert not re.search(r'\b(esecuzioni|controvalore|saldi|spiegazioni|riferimento|osservato|Apri|Nessuna|Pagina|Precedenti|Successive)\b',english_copy,re.I)
        for name in ['report.md','extended-report.md','instructions.md']:
            assert (SITE/'downloads'/name).read_text(encoding='utf-8').startswith('# ')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        for image in page.locator('img').all():
            image.evaluate('(e)=>e.loading="eager"')
            page.wait_for_function('(e)=>e.complete&&e.naturalWidth>0',arg=image.element_handle())
        page.screenshot(path=str(OUT/'desktop.png'),full_page=True)
        page.click('#tab-WT02')
        assert page.locator('#tab-WT02').get_attribute('aria-selected')=='true'
        assert '237 / 237' in page.locator('#case-panel').inner_text()
        page.click('#case-episode')
        assert page.evaluate('findingsSiteDiagnostics().evidenceFiltered')==2
        assert '396323' in page.locator('#evidence-table').inner_text()
        page.click('#clear-episode')
        assert page.evaluate('findingsSiteDiagnostics().evidenceFiltered')==474
        page.fill('#row-search','396323')
        assert page.evaluate('findingsSiteDiagnostics().evidenceFiltered')==1
        page.fill('#row-search','not-present')
        assert 'No executions' in page.locator('#evidence-table').inner_text()
        page.fill('#row-search','')
        page.select_option('#case-filter','all')
        page.click('#next-page')
        assert page.evaluate('findingsSiteDiagnostics().page')==1
        page.click('#prev-page')
        page.click('#tab-WT01')
        page.click('#case-episode')
        assert page.evaluate('findingsSiteDiagnostics().evidenceFiltered')==3
        for row in ['603811','603831','603840']:
            assert row in page.locator('#evidence-table').inner_text()
        page.click('#tab-DQ01')
        assert '202' in page.locator('#case-panel').inner_text()
        page.set_viewport_size({'width':375,'height':850})
        page.wait_for_timeout(200)
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.screenshot(path=str(OUT/'mobile.png'),full_page=True)
        page.set_viewport_size({'width':320,'height':850})
        page.wait_for_timeout(200)
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        for image in page.locator('img').all():
            image.scroll_into_view_if_needed()
            assert image.evaluate('(e)=>e.complete&&e.naturalWidth>0')
        # Validate every local href/src without making external requests.
        for attribute in ['href','src']:
            for element in page.locator(f'[{attribute}]').all():
                value=element.get_attribute(attribute)
                if value.startswith(('#','https:','http:','data:')):
                    continue
                target=SITE/unquote(value.split('#')[0])
                assert target.is_file(),value
        page.goto((SITE/'trader-map.html').as_uri()+'#group=G02')
        page.wait_for_function('typeof traderMapDiagnostics === "function"')
        assert page.evaluate('traderMapDiagnostics().mode')=='group:G02'
        assert page.evaluate('traderMapDiagnostics().visibleAccounts')==10
        assert page.evaluate('traderMapDiagnostics().layer')=='executions'
        page.goto((SITE/'trader-map.html').as_uri()+'#group=MC149')
        page.wait_for_function('traderMapDiagnostics().mode === "group:MC149"')
        behavioral=page.evaluate('traderMapDiagnostics()')
        assert behavioral['layer']=='behavioral' and behavioral['visibleAccounts']==2
        assert behavioral['visibleEdges']==1 and behavioral['visibleQuote'] is None
        assert behavioral['allVisiblePositionsFinite']
        assert page.locator('#edges line').get_attribute('stroke-dasharray')=='6 5'
        page.wait_for_timeout(400)  # Let the initial ResizeObserver finish rebuilding the map.
        page.locator('#edges line').dispatch_event('click')
        assert 'did not trade with each other' in page.locator('#detail').inner_text()
        assert '60' in page.locator('#detail').inner_text()
        page.screenshot(path=str(OUT/'behavioral-map.png'),full_page=True)
        page.goto((SITE/'trader-map.html').as_uri()+'#group=COPY06')
        page.wait_for_function('traderMapDiagnostics().mode === "group:COPY06"')
        assert page.evaluate('traderMapDiagnostics().visibleAccounts')==3
        assert page.evaluate('traderMapDiagnostics().visibleEdges')==3
        page.goto((SITE/'trader-map.html').as_uri()+'#account=1997')
        page.wait_for_function('traderMapDiagnostics().selected === "1997"')
        assert page.evaluate('traderMapDiagnostics().selected')=='1997'
        assert not errors,errors
        assert not external,external
        browser.close()
    result=dict(status='PASS',initial_view=initial,initial_html_bytes=(SITE/'index.html').stat().st_size,
        checks=['2299 evidence rows match scope','ten nodes and 45 actual network edges',
                'case tabs and exact source-row episode selection','filtering and pagination',
                'no competitor comparison, PR inventory or commit browser in the site',
                '320px and 375px layouts without document overflow','all local linked assets exist',
                'all charts load','map group/account deep links','extended evidence pagination and three relationships',
                'four external-offset comparisons','behavioral map dashed edges with no trade notional',
                'English navigation, case details and map copy','finding-to-case shortcuts',
                'no JavaScript errors','no external runtime requests'],
        limitation='UI and local computation checks; no certification of misconduct')
    (OUT/'verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
