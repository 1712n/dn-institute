"""Optional browser smoke checks. Requires Playwright and its Chromium browser."""
import csv
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def main():
    with (ROOT / 'outputs/accounts.csv').open(newline='', encoding='utf-8') as f:
        accounts = list(csv.DictReader(f))
    with (ROOT / 'outputs/account_pairs.csv').open(newline='', encoding='utf-8') as f:
        pairs = list(csv.DictReader(f))
    top_50 = {a['account_id'] for a in accounts[:50]}
    expected_edges = [p for p in pairs if p['account_a'] in top_50 and p['account_b'] in top_50]
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={'width': 1440, 'height': 1100})
        errors, external_requests = [], []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.on('request', lambda r: external_requests.append(r.url) if r.url.startswith(('http:', 'https:')) else None)
        page.goto((ROOT / 'outputs/trader-map.html').as_uri())
        page.wait_for_function('typeof traderMapDiagnostics === "function"')
        page.wait_for_timeout(400)  # Allow the initial ResizeObserver to settle.
        initial = page.evaluate('traderMapDiagnostics()')
        assert initial['accounts'] == len(accounts)
        assert initial['relationships'] == len(pairs)
        assert initial['candidateEdges'] == len(expected_edges)
        assert initial['visibleAccounts'] == 50
        assert initial['visibleEdges'] == 150
        expected_quote = sum(float(p['notional_quote']) for p in expected_edges[:150])
        assert abs(initial['visibleQuote'] - expected_quote) < .001
        assert initial['allVisiblePositionsFinite']
        page.wait_for_timeout(1500)
        page.screenshot(path=str(ROOT / 'outputs/trader-map-desktop.png'), full_page=True)
        page.select_option('#scope', '20')
        assert page.evaluate('traderMapDiagnostics().visibleAccounts') == 20
        page.select_option('#metric', 'fills')
        assert '10416' in page.locator('#ranking button').first.inner_text()
        page.select_option('#edge-limit', 'all')
        result = page.evaluate('traderMapDiagnostics()')
        assert result['visibleEdges'] == result['candidateEdges']
        page.fill('#account-search', 'not-an-account')
        page.click('#search-button')
        assert 'not found' in page.locator('#error').inner_text()
        page.fill('#account-search', '58')
        page.click('#search-button')
        result = page.evaluate('traderMapDiagnostics()')
        assert result['mode'] == 'focus' and result['selected'] == '58'
        assert result['visibleAccounts'] <= 21
        page.click('#example')
        assert '58 ↔ 8240' in page.locator('#detail').inner_text()
        assert '474' in page.locator('#detail').inner_text()
        page.click('#edge-b')
        assert page.evaluate('traderMapDiagnostics().selected') == '8240'
        if page.locator('#group-example').is_visible():
            page.click('#group-example')
            assert page.evaluate('traderMapDiagnostics().visibleAccounts') == 10
            assert page.evaluate('traderMapDiagnostics().mode') == 'group:G02'
            assert '1623' in page.locator('#case-context').inner_text().replace(',', '')
        page.click('#zoom-in')
        page.click('#fit')
        page.select_option('#scope', '200')
        page.select_option('#edge-limit', '300')
        page.wait_for_timeout(500)
        assert page.evaluate('traderMapDiagnostics().visibleAccounts') == 200
        assert page.evaluate('traderMapDiagnostics().allVisiblePositionsFinite')
        page.set_viewport_size({'width': 375, 'height': 850})
        page.wait_for_timeout(500)
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.select_option('#scope', '20')
        page.wait_for_timeout(500)
        page.screenshot(path=str(ROOT / 'outputs/trader-map-mobile.png'), full_page=True)
        page.set_viewport_size({'width': 320, 'height': 850})
        page.wait_for_timeout(500)
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert not errors, errors
        assert not external_requests, external_requests
        browser.close()
    result = {'status': 'PASS', 'initial_view': initial,
              'checks': ['all account and relationship counts match CSVs', 'visible edge notional matches CSVs',
                         'top 20 and top 200 views', 'ranking metric switch', 'all-edge selection',
                         'invalid ID feedback', 'account focus', '58-8240 relationship detail',
                         'investigation group view when available',
                         'zoom controls', '375px and 320px layouts', 'no JavaScript errors',
                         'no external network requests']}
    (ROOT / 'outputs/trader-map-checks.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
