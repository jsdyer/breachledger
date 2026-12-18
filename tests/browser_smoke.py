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
    page.wait_for_selector('#topics')
    assert not page.is_visible('#outages')
    assert page.is_visible('#print') and page.url.endswith('/protect/#notice')
    assert page.is_visible('#step-verify-notice')
    before = page.url
    page.check('#topics input[value="sin"]')
    page.check('#topics input[value="contact"]')
    assert page.is_visible('#step-sin-exposure') and page.is_visible('#step-contact-data')
    assert page.is_visible('#step-change-passwords') and not page.is_visible('#step-payment-data')
    page.check('#step-sin-exposure')
    assert page.inner_text('#count').startswith('1 of ')
    assert page.url == before and not page.evaluate("localStorage.getItem('coolcode:breachledger:checklist-v1')")
    shot('notice')
    page.click('.scenarios a[href="#during"]')
    page.wait_for_selector('#step-payment-check')
    assert page.is_visible('#step-reconcile') and not page.is_visible('#step-cash')
    assert page.inner_text('#count').startswith('0 of ')
    page.click('.scenarios a[href="#fraud"]')
    page.wait_for_selector('#step-bank-contact')
    assert page.is_visible('a[href="tel:+18884958501"]')
    page.click('.scenarios a[href="#all"]')
    page.wait_for_selector('#step-cash')
    assert page.is_checked('#step-sin-exposure') and page.is_visible('#step-payment-data')
    assert 'small bills' in page.inner_text('#outages')
    assert 'encrypted' in page.inner_text('#backups')
    page.click('.specific')
    page.wait_for_selector('#topics')
    assert page.is_checked('#topics input[value="sin"]')
    page.reload()
    page.wait_for_selector('#topics')
    assert not page.is_checked('#topics input[value="sin"]')
    page.goto(url+'protect/')
    page.wait_for_selector('#step-cash')
    shot('checklist')
    page.check('#step-cash')
    page.reload()
    assert not page.is_checked('#step-cash')
    page.click('.preferences summary')
    page.check('#remember')
    page.check('#step-cash')
    page.reload()
    assert page.is_checked('#step-cash')
    if not page.is_visible('#remember'):
        page.click('.preferences summary')
    page.uncheck('#remember')
    page.reload()
    assert not page.is_checked('#step-cash')
    page.emulate_media(media='print')
    assert not page.is_visible('.planbar') and page.is_visible('#fraud') and page.is_visible('#backups')
    assert page.is_visible('.paper')
    page.emulate_media(media='screen')
    if local:
        page.check('#step-cash')
        with tempfile.TemporaryDirectory() as folder:
            with page.expect_download() as result:
                page.click('#download')
            path = Path(folder)/result.value.suggested_filename
            result.value.save_as(path)
            offline = browser.new_page(viewport={'width': width, 'height': 905})
            offline.set_default_timeout(6500)
            requests = []
            offline.on('request', lambda request: requests.append(request.url))
            offline.on('pageerror',lambda e: errors.append(str(e)))
            offline.context.set_offline(True)
            offline.goto(path.as_uri())
            offline.wait_for_selector('#print')
            assert not offline.is_checked('#step-cash') and not offline.locator('#remember').count()
            offline.click('.scenarios a[href="#prepare"]')
            offline.check('#step-cash')
            assert offline.inner_text('#count').startswith('1 of ')
            offline.click('.scenarios a[href="#notice"]')
            offline.check('#topics input[value="password"]')
            assert offline.is_visible('#step-protect-login') and not offline.is_visible('#step-sin-exposure')
            assert offline.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
            assert not any(not req.startswith('file:') for req in requests),requests
            offline.close()
            plain = browser.new_page(java_script_enabled=False)
            plain.goto(path.as_uri())
            assert plain.is_visible('#step-cash') and plain.is_visible('#step-report-fraud')
            assert not plain.is_visible('#print')
            plain.close()
    page.goto(url+'trends/')
    shot('trends')
    ont=page.locator('a[href="../?region=Ontario"]')
    count=ont.locator('b').inner_text()
    ont.click()
    page.wait_for_selector('.record')
    assert page.input_value('#region')=='Ontario' and page.inner_text('#total').split()[0]==count
    page.click('#reset')
    page.click('a[href="./trends/#ai"]')
    page.wait_for_selector('#ai .ai-cases')
    shot('ai')
    page.click('a[href="../?ai=any"]')
    page.wait_for_selector('#results .ai-badge')
    assert page.input_value('#ai') == 'any'
    assert page.locator('.record').count() == page.locator('.ai-badge').count()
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
