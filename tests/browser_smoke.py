"""Exercise the Pages subpath and public visitor journeys, without arbitrary outbound traffic."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import os
import shutil
import tempfile
import threading
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def check(browser, url, width, pictures, local):
    phone = width < 600
    page = browser.new_page(viewport={'width': width, 'height': 905})
    page.set_default_timeout(13000)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    if local:
        page.route('**/assets/tool-metrics.js', lambda r:r.fulfill(content_type='text/javascript',body=''))
    def fits():
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"),(page.url,width)
    def shot(name):
        fits()
        page.screenshot(path=pictures / f'{name}-{width}.png')

    page.goto(url)
    page.wait_for_selector('#results .record')
    assert 'public reports' in page.inner_text('#total')
    shot('home')
    page.fill('#search','PowerSchool')
    page.locator('.record summary').first.click()
    target=page.locator('.record .focuslink').first
    assert target.get_attribute('href')=='./cases/powerschool/'
    target.click()
    page.wait_for_selector('#board')
    assert 'health card' in page.inner_text('#summary')
    assert 'board=Toronto+DSB' in page.locator('#schools').get_attribute('href')
    page.select_option('#board','cape-breton')
    assert '250' in page.inner_text('#summary')
    assert 'province=NS&board=Cape+Breton+Victoria+Regional+Centre+for+Education' in page.locator('#schools').get_attribute('href')
    shot('board')
    page.select_option('#role','staff-after')
    assert 'ruled out SINs' in page.inner_text('#summary')
    page.select_option('#board','other')
    assert 'unknown' in page.inner_text('#summary')
    page.locator('.kit a').first.click()
    page.wait_for_selector('#notice')
    assert page.url.endswith('/protect/#notice')
    assert 'small bills' in page.inner_text('#outages')
    assert 'encrypted' in page.inner_text('#backups')
    assert page.is_visible('#print')
    page.goto(url+'protect/')
    shot('checklist')
    page.check('#step-cash')
    page.reload()
    assert not page.is_checked('#step-cash')
    page.check('#remember')
    page.check('#step-cash')
    page.reload()
    assert page.is_checked('#step-cash')
    page.uncheck('#remember')
    page.reload()
    assert not page.is_checked('#step-cash')
    page.emulate_media(media='print')
    assert not page.is_visible('.planbar') and page.is_visible('#fraud') and page.is_visible('#backups')
    page.emulate_media(media='screen')
    page.goto(url+'trends/')
    shot('trends')
    ont=page.locator('a[href="../?region=Ontario"]')
    count=ont.locator('b').inner_text()
    ont.click()
    page.wait_for_selector('.record')
    assert page.input_value('#region')=='Ontario' and page.inner_text('#total').split()[0]==count
    page.click('#reset')
    page.click('#toggle')
    page.select_option('#ai','confirmed')
    assert 'Interac' in page.inner_text('#results')
    assert 'Bell Canada' not in page.inner_text('#results')
    fits()
    page.click('#reset')
    page.fill('#search','<img src=x onerror=alert(1)>')
    assert 'cannot rule out' in page.inner_text('#results')
    assert not page.locator('#results img').count()
    page.click('#reset')
    page.locator('#watch summary').click()
    page.fill('#term','McMaster')
    page.locator('#save button').click()
    page.check('#only')
    assert 'McMaster' in page.inner_text('#results')
    page.reload()
    page.wait_for_selector('.record')
    if not page.is_visible('#term'):
        page.locator('#watch summary').click()
    page.locator('#saved button').first.click()
    assert not page.locator('#saved button').count()
    if local:
        page.route('**/data/latest.json',lambda r:r.fulfill(status=503,body='unavailable'))
        page.reload()
        page.wait_for_selector('#total:text("The index could not load")')
        assert page.is_visible('a[href="./protect/#notice"]')
    assert not errors, errors
    page.close()


def main():
    pictures = ROOT / 'browser-checks'
    pictures.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        shutil.copytree(ROOT/'dist', Path(temp)/'breachledger')
        server = ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=temp))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH') or None)
                live = os.getenv('CHECK_LIVE') == '1'
                url = 'https://coolcode.ca/breachledger/' if live else f'http://127.0.0.1:{server.server_port}/breachledger/'
                for width in (1280,360):
                    check(browser,url,width,pictures,not live)
                    print(f'{width}px visitor checks passed')
                browser.close()
        finally:
            server.shutdown()


if __name__=='__main__':
    main()
