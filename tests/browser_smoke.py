"""End-to-end smoke test against Chrome and the production Waitress server.

Uses an isolated Chrome profile and temporary application database. Screenshots and
a printed review are written to artifacts/. CHROME_BIN can override the browser.
"""
import base64
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CHROME = os.environ.get('CHROME_BIN', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
ARTIFACTS = ROOT / 'artifacts'


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def wait_for(fn, message, timeout=15):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        try:
            result = fn()
            if result:
                return result
        except (OSError, ValueError):
            pass
        time.sleep(.1)
    raise AssertionError('Timed out: ' + message)


class CDP:
    """Small synchronous WebSocket transport for Chrome DevTools Protocol."""
    def __init__(self, url):
        u = urlparse(url)
        self.sock = socket.create_connection((u.hostname, u.port), timeout=15)
        key = base64.b64encode(os.urandom(16)).decode()
        request = f'GET {u.path} HTTP/1.1\r\nHost: {u.netloc}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n'
        self.sock.sendall(request.encode())
        headers = b''
        while b'\r\n\r\n' not in headers:
            headers += self.sock.recv(1)
        if not headers.startswith(b'HTTP/1.1 101 '):
            raise RuntimeError(headers.decode())
        self.seq = 0
        self.errors = []

    def receive(self, n):
        data = b''
        while len(data) < n:
            chunk = self.sock.recv(n - len(data))
            if not chunk:
                raise EOFError('Chrome closed its debugging socket')
            data += chunk
        return data

    def call(self, method, params=None):
        self.seq += 1
        payload = json.dumps(dict(id=self.seq, method=method, params=params or {})).encode()
        length = len(payload)
        head = bytes([0x81, 0x80 | length]) if length < 126 else (bytes([0x81, 0xfe]) + struct.pack('!H', length) if length < 65536 else bytes([0x81, 0xff]) + struct.pack('!Q', length))
        mask = os.urandom(4)
        self.sock.sendall(head + mask + bytes(ch ^ mask[i % 4] for i, ch in enumerate(payload)))
        while True:
            first, second = self.receive(2)
            n = second & 127
            if n == 126:
                n = struct.unpack('!H', self.receive(2))[0]
            elif n == 127:
                n = struct.unpack('!Q', self.receive(8))[0]
            mask = self.receive(4) if second & 128 else None
            raw = self.receive(n)
            if mask:
                raw = bytes(ch ^ mask[i % 4] for i, ch in enumerate(raw))
            if first & 15 == 8:
                raise EOFError('Chrome closed connection')
            message = json.loads(raw)
            if message.get('method') == 'Runtime.exceptionThrown':
                self.errors.append(message)
            if message.get('id') == self.seq:
                if 'error' in message:
                    raise RuntimeError(message['error'])
                return message.get('result', {})

    def js(self, expression):
        result = self.call('Runtime.evaluate', dict(expression=expression, returnByValue=True, awaitPromise=True))
        if 'exceptionDetails' in result:
            raise AssertionError(result['exceptionDetails'])
        return result.get('result', {}).get('value')

    def wait(self, expression):
        return wait_for(lambda: self.js(expression), expression)

    def click(self, selector):
        self.wait(f'!!document.querySelector({json.dumps(selector)})')
        self.js(f'document.querySelector({json.dumps(selector)}).click()')

    def fill(self, selector, value):
        self.js(f'(() => {{ const el=document.querySelector({json.dumps(selector)}); el.value={json.dumps(value)}; el.dispatchEvent(new Event("input",{{bubbles:true}})); }})()')

    def screenshot(self, name):
        data = self.call('Page.captureScreenshot', {'captureBeyondViewport': True})['data']
        (ARTIFACTS / name).write_bytes(base64.b64decode(data))


def run():
    ARTIFACTS.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='policy-assist-browser-') as temp:
        http_port, debug_port = free_port(), free_port()
        base = f'http://127.0.0.1:{http_port}'
        env = {**os.environ, 'POLICY_ASSIST_LOAD_ENV':'0', 'POLICY_ASSIST_DB': str(Path(temp) / 'test.db')}
        app_log = open(Path(temp) / 'server.log', 'w')
        chrome_log = open(Path(temp) / 'chrome.log', 'w')

        def start_server():
            process = subprocess.Popen([sys.executable, str(ROOT/'backend.py'), '--port', str(http_port)], env=env, stdout=app_log, stderr=app_log)
            wait_for(lambda: urlopen(base+'/api/health', timeout=1).status == 200, 'application server')
            return process

        server = start_server()
        browser = subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check', '--disable-background-networking', f'--remote-debugging-port={debug_port}', f'--user-data-dir={temp}/chrome', 'about:blank'], stdout=chrome_log, stderr=chrome_log)
        cdp = None
        try:
            debug = f'http://127.0.0.1:{debug_port}'
            wait_for(lambda: urlopen(debug+'/json/version', timeout=1).status == 200, 'Chrome debugger')
            with urlopen(Request(debug+'/json/new?about:blank', method='PUT')) as response:
                target = json.load(response)
            cdp = CDP(target['webSocketDebuggerUrl'])
            cdp.call('Runtime.enable')
            cdp.call('Page.enable')
            cdp.call('Emulation.setDeviceMetricsOverride', dict(width=1440, height=1080, deviceScaleFactor=1, mobile=False))
            cdp.call('Page.navigate', {'url': base})
            cdp.wait('!!document.querySelector("#question")')
            cdp.screenshot('home-desktop.png')
            print('PASS: app loads through Waitress', flush=True)

            cdp.click('[data-kind="graduation"]')
            assert '毕业' in cdp.js('document.querySelector("#question").value')
            assert not cdp.js('!!document.querySelector("#profile-form")')
            cdp.click('#question-form [type="submit"]')
            cdp.wait('!!document.querySelector("#profile-form")')
            cdp.fill('[name="project"]', 'yes')
            cdp.click('#profile-form [type="submit"]')
            cdp.wait('!!document.querySelector(".answer-panel")')
            original = cdp.js('location.hash.split("/")[1]')
            assert cdp.js('document.querySelectorAll(".checks .badge.met").length') == 4
            cdp.click('.exception summary')
            cdp.click('[data-source="grad-general"]')
            cdp.wait('document.querySelector("#source-record-status")?.textContent.includes("已记录")')
            assert '30' in cdp.js('document.querySelector("dialog blockquote").textContent')
            cdp.call('Input.dispatchKeyEvent', {'type':'keyDown', 'key':'Escape', 'code':'Escape', 'windowsVirtualKeyCode':27})
            cdp.wait('!document.querySelector("dialog").open')
            cdp.wait('!!document.querySelector(".source-button.opened")')
            assert cdp.js('document.activeElement.dataset.source') == 'grad-general'
            assert cdp.js('document.querySelector(".exception").open')
            cdp.screenshot('graduation-result.png')
            print('PASS: graduation, evidence drawer, Escape and exceptions', flush=True)

            cdp.click(f'a[href="#review/{original}"]')
            cdp.wait('!!document.querySelector("[data-action=save]")')
            cdp.click('[data-action="save"]')
            cdp.wait('document.querySelector("#saved-count").textContent === "1"')
            cdp.click('[data-nav="saved"]')
            cdp.wait('!!document.querySelector(".saved-card")')
            cdp.click(f'a[href="#review/{original}"]')
            cdp.wait('!!document.querySelector("[data-action=edit]")')
            cdp.click('[data-action="edit"]')
            cdp.wait('!!document.querySelector("#profile-form")')
            cdp.fill('[name="credits"]', '29')
            cdp.click('#profile-form [type="submit"]')
            cdp.wait('!!document.querySelector(".answer-panel")')
            assert cdp.js('location.hash.split("/")[1]') != original
            assert cdp.js('document.querySelectorAll(".checks .badge.unmet").length') == 1
            print('PASS: save, reopen and edit into a new snapshot', flush=True)

            cdp.click('[data-nav="home"]')
            cdp.wait('!!document.querySelector("#question")')
            cdp.click('[data-kind="exchange"]')
            cdp.click('#question-form [type="submit"]')
            cdp.wait('!!document.querySelector("#profile-form")')
            assert cdp.js('document.querySelector("#missing-fields").textContent') == '写作'
            cdp.click('#profile-form [type="submit"]')
            assert cdp.js('location.hash') == '#profile', 'Missing acknowledgement must block submission'
            cdp.click('[name="acknowledge_missing"]')
            cdp.click('#profile-form [type="submit"]')
            cdp.wait('!!document.querySelector(".answer-panel")')
            exchange = cdp.js('location.hash.split("/")[1]')
            assert cdp.js('document.querySelectorAll(".checks .badge.missing").length') == 1
            cdp.click('[data-action="compare"]')
            cdp.wait('document.querySelector("#source-record-status")?.textContent.includes("已记录")')
            assert cdp.js('document.querySelectorAll(".compare-grid article").length') == 2
            assert '6.0' in cdp.js('document.querySelector(".compare-grid").textContent')
            assert '6.5' in cdp.js('document.querySelector(".compare-grid").textContent')
            cdp.screenshot('source-comparison.png')
            cdp.click('[data-action="close-source"]')
            cdp.wait('!document.querySelector("dialog").open')
            cdp.click(f'a[href="#review/{exchange}"]')
            cdp.wait('!!document.querySelector("[data-action=save]")')
            cdp.click('[data-action="save"]')
            cdp.wait('document.querySelector("#saved-count").textContent === "2"')
            cdp.screenshot('exchange-review.png')
            pdf = cdp.call('Page.printToPDF', {'printBackground': True, 'paperWidth':8.27, 'paperHeight':11.69})
            (ARTIFACTS/'exchange-review.pdf').write_bytes(base64.b64decode(pdf['data']))
            print('PASS: missing-score acknowledgement, source conflict, save and PDF', flush=True)

            cdp.click('[data-action="edit"]')
            cdp.wait('!!document.querySelector("#profile-form")')
            cdp.fill('[name="writing"]', '6.5')
            cdp.click('[name="language_exempt"]')
            cdp.click('[name="language_exempt"]')
            assert cdp.js('document.querySelector("#missing-notice").hidden'), 'Restored valid scores must not be flagged missing'
            cdp.fill('[name="writing"]', '')
            cdp.click('[name="language_exempt"]')
            assert cdp.js('document.querySelector("#language-fields").hidden')
            assert cdp.js('document.querySelector("#missing-notice").hidden')
            cdp.click('#profile-form [type="submit"]')
            cdp.wait('!!document.querySelector(".answer-panel")')
            assert '语言豁免资格' in cdp.js('document.querySelector(".checks").textContent')
            assert cdp.js('document.querySelectorAll(".checks .badge.missing").length') == 0
            print('PASS: language exemption remains unresolved', flush=True)

            server.terminate()
            server.wait(timeout=5)
            server = start_server()
            cdp.call('Page.navigate', {'url':base+'/?restart=1#saved'})
            cdp.wait('document.querySelectorAll(".saved-card").length === 2')
            cdp.click(f'a[href="#review/{original}"]')
            cdp.wait('!!document.querySelector(".checks")')
            assert '30' in cdp.js('document.querySelector(".checks").textContent')
            cdp.click('[data-nav="saved"]')
            cdp.wait('document.querySelectorAll(".saved-card").length === 2')
            cdp.screenshot('saved-reviews.png')
            print('PASS: saved records survive a full backend restart', flush=True)

            cdp.call('Emulation.setDeviceMetricsOverride', dict(width=390, height=844, deviceScaleFactor=1, mobile=True))
            cdp.click('[data-nav="home"]')
            cdp.wait('!!document.querySelector("#question")')
            assert cdp.js('document.documentElement.scrollWidth <= window.innerWidth'), 'Mobile overflow'
            cdp.screenshot('home-mobile.png')
            cdp.fill('#question', '奖学金申请')
            cdp.click('#question-form [type="submit"]')
            assert '尚未接入' in cdp.js('document.querySelector("#question-error").textContent')
            cdp.click('[data-kind="exchange"]')
            cdp.click('#question-form [type="submit"]')
            cdp.wait('!!document.querySelector("#profile-form")')
            assert cdp.js('document.documentElement.scrollWidth <= window.innerWidth'), 'Profile mobile overflow'
            cdp.screenshot('profile-mobile.png')
            assert not cdp.errors, cdp.errors
            print('PASS: mobile layout, unsupported question handling; no uncaught JS errors', flush=True)

            # Switch in place: no lost form values or missing-data acknowledgement.
            cdp.fill('[name="gpa"]', '3.25')
            cdp.click('[name="acknowledge_missing"]')
            cdp.click('header [data-language="en"]')
            cdp.wait('document.documentElement.lang === "en"')
            assert cdp.js('document.querySelector("[name=gpa]").value') == '3.25'
            assert cdp.js('document.querySelector("[name=acknowledge_missing]").checked')
            assert cdp.js('document.querySelector("[name=degree]").value') == '硕士'
            assert 'Master' in cdp.js('document.querySelector("[name=degree]").selectedOptions[0].textContent')
            assert 'Writing' in cdp.js('document.querySelector("#missing-fields").textContent'), cdp.js('({missing: document.querySelector("#missing-fields").textContent, language:I18n.language, label:I18n.translate("写作"), body:document.querySelector("main").innerText})')
            assert cdp.js('document.documentElement.scrollWidth <= innerWidth')
            cdp.screenshot('profile-english-mobile.png')

            def audit_english(label):
                untranslated = cdp.js(r'''(() => {
                    const out=[]; const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
                    let n; while(n=w.nextNode()) {
                        if(n.parentElement.closest('[data-no-translate], [hidden], script, style, textarea')) continue;
                        if(/[\u3400-\u9fff]/.test(n.nodeValue)) out.push(n.nodeValue.trim());
                    } return [...new Set(out)];
                })()''')
                assert not untranslated, f'{label}: untranslated UI {untranslated}'

            audit_english('profile')
            cdp.click('#profile-form [type="submit"]')
            cdp.wait('!!document.querySelector(".answer-panel")')
            audit_english('result')
            bilingual_review = cdp.js('location.hash.split("/")[1]')
            cdp.click('[data-action="compare"]')
            cdp.wait('document.querySelector("#source-record-status")?.textContent.includes("Source view recorded")')
            audit_english('source comparison')
            assert cdp.js('document.querySelector("dialog .original-source blockquote").textContent.includes("申请人")')
            cdp.click('dialog [data-language="zh-CN"]')
            assert cdp.js('document.querySelector("dialog").open')
            assert '并排核对' in cdp.js('document.querySelector("#source-title").textContent')
            cdp.click('dialog [data-language="en"]')
            assert cdp.js('document.querySelector("dialog").open')
            assert cdp.js('document.documentElement.scrollWidth <= innerWidth')
            cdp.screenshot('sources-english-mobile.png')
            cdp.click('[data-action="close-source"]')
            cdp.wait('!document.querySelector("dialog").open')
            cdp.click(f'a[href="#review/{bilingual_review}"]')
            cdp.wait('!!document.querySelector("[data-action=save]")')
            audit_english('review')
            assert 'lang=en' in cdp.js('document.querySelector("a[download]").href')
            exported = cdp.js('(async()=>await (await fetch(document.querySelector("a[download]").href)).text())()')
            assert 'Policy-Assist Review Summary' in exported
            assert 'Original passage (Chinese)' in exported
            assert cdp.js('document.documentElement.scrollWidth <= innerWidth')
            cdp.click('[data-action="save"]')
            cdp.wait('document.querySelector("#saved-count").textContent === "3"')
            cdp.click('[data-nav="saved"]')
            cdp.wait('document.querySelectorAll(".saved-card").length === 3')
            audit_english('saved')
            cdp.click('[data-nav="help"]')
            cdp.wait('!!document.querySelector(".help-grid")')
            audit_english('help')
            cdp.click('[data-nav="home"]')
            cdp.wait('!!document.querySelector("#question")')
            audit_english('home')
            cdp.click('[data-kind="graduation"]')
            assert cdp.js('document.querySelector("#question").value').startswith('I am a 2024 MSc Computer Science student')
            cdp.fill('#question', '毕业学分要求：开始核查')
            cdp.click('header [data-language="zh-CN"]')
            assert cdp.js('document.querySelector("#question").value') == '毕业学分要求：开始核查'
            cdp.click('header [data-language="en"]')
            cdp.click('#question-form [type="submit"]')
            cdp.wait('!!document.querySelector("#profile-form")')
            assert cdp.js('document.querySelector(".question-quote").textContent') == '毕业学分要求：开始核查'
            audit_english('user-authored question preserved')
            cdp.call('Page.navigate', {'url':base})
            cdp.wait('!!document.querySelector("#question") && document.documentElement.lang === "en"')
            assert cdp.js('document.querySelector("header [data-language=en]").getAttribute("aria-pressed")') == 'true'
            cdp.screenshot('home-english-mobile.png')
            cdp.call('Emulation.setDeviceMetricsOverride', dict(width=1440, height=1080, deviceScaleFactor=1, mobile=False))
            cdp.screenshot('home-english-desktop.png')
            assert not cdp.errors, cdp.errors
            print('PASS: bilingual pages, unchanged drafts, modal switching, original sources, English export and persisted language', flush=True)

            # An incognito browser context has its own cookie and cannot access
            # the first visitor's records, even with a known session URL.
            with urlopen(debug+'/json/version') as response:
                browser_control = CDP(json.load(response)['webSocketDebuggerUrl'])
            isolated_context = browser_control.call('Target.createBrowserContext')['browserContextId']
            isolated_target = browser_control.call('Target.createTarget', {'url':'about:blank', 'browserContextId':isolated_context})['targetId']
            isolated = CDP(f'ws://127.0.0.1:{debug_port}/devtools/page/{isolated_target}')
            try:
                isolated.call('Runtime.enable')
                isolated.call('Page.enable')
                isolated.call('Page.navigate', {'url':base+'/#saved'})
                isolated.wait('!!document.querySelector(".empty-state")')
                assert isolated.js('(async()=>await (await fetch("/api/reviews")).json())()') == []
                for suffix in ['', '/export?lang=en']:
                    url = '/api/sessions/' + original + suffix
                    assert isolated.js(f'(async()=>(await fetch({json.dumps(url)})).status)()') == 404
                assert not isolated.errors
            finally:
                isolated.sock.close()
                browser_control.call('Target.disposeBrowserContext', {'browserContextId':isolated_context})
                browser_control.sock.close()
            print('PASS: independent browser cannot list, read or export another visitor’s reviews', flush=True)
            cdp.js("location.hash='home'")
            cdp.wait('!!document.querySelector("#review-source")')
            assert not cdp.js('!!document.querySelector("[data-nav=documents]")')
            cdp.js("document.querySelector('[data-source-choice=document]').click()")
            cdp.wait("document.querySelector('[data-source-choice=document]').getAttribute('aria-pressed') === 'true' && !document.querySelector('#article-source-fields').hidden")
            cdp.fill('#question', 'deadline')
            cdp.js("""(() => { const dt = new DataTransfer();
              dt.items.add(new File(['Application deadline: March 15.\\nApplicants need 30 credits.'], 'article.txt', {type:'text/plain'}));
              document.querySelector('#review-file').files = dt.files; })()""")
            cdp.screenshot('unified-start-review.png')
            cdp.click('#question-form [type="submit"]')
            cdp.wait('!!document.querySelector("#document-background")')
            assert cdp.js('location.hash') == '#profile'
            assert cdp.js('document.querySelector("#main").textContent.includes("Paragraph 1")')
            cdp.screenshot('document-search-english.png')
            cdp.click('[name="passages"]')
            cdp.fill('#document-background textarea', 'I plan to apply before March 15.')
            cdp.click('#document-background [type="submit"]')
            cdp.wait('!!document.querySelector("#document-check-form")')
            cdp.fill('[name="value-0"]', 'I will apply March 1.')
            cdp.fill('[name="reason-0"]', 'March 1 is before March 15.')
            cdp.fill('[name="status-0"]', 'met')
            cdp.click('[name="scope"]')
            cdp.click('#document-check-form [type="submit"]')
            cdp.wait('document.querySelector("#document-check-form [role=alert]")?.textContent.includes("open the source")')
            cdp.click('#document-check-form [data-action="source"]')
            cdp.wait('document.querySelector("#source-record-status")?.textContent.includes("recorded")')
            cdp.click('[data-action="close-source"]')
            assert cdp.js('document.querySelector("[name=value-0]").value') == 'I will apply March 1.'
            cdp.click('#document-check-form [type="submit"]')
            cdp.wait('location.hash.startsWith("#review/") && !!document.querySelector("[data-action=save]")')
            article_review = cdp.js('location.hash.split("/")[1]')
            cdp.click('[data-action="save"]')
            cdp.wait('document.querySelector(".page-title")?.textContent.includes("Saved")')
            cdp.js("location.hash='saved'")
            cdp.wait('document.querySelector("#main")?.textContent.includes("Uploaded article review")')
            cdp.click(f'a[href="#review/{article_review}"]')
            cdp.wait('document.querySelector("#main")?.textContent.includes("March 1 is before March 15")')
            cdp.screenshot('document-review-summary.png')
            cdp.js("location.hash='home'")
            cdp.wait('!!document.querySelector("#review-document")?.value')
            cdp.fill('#question', 'volcano')
            cdp.click('#question-form [type="submit"]')
            cdp.wait('document.querySelector("#main")?.textContent.includes("No matching")')
            cdp.click('#browse-review-evidence')
            cdp.wait('!!document.querySelector("#document-background")')
            assert cdp.js('document.querySelector("#main").textContent.includes("March 15")')
            cdp.js("location.hash='home'")
            cdp.wait('!!document.querySelector("#review-document")?.value')
            cdp.js('window.confirm = () => true')
            cdp.click('#remove-review-document')
            cdp.wait('document.querySelector("#review-document")?.options.length === 1')
            assert not cdp.errors, cdp.errors
            print('PASS: article upload, cited search, no-match feedback and deletion', flush=True)
            print('BROWSER SMOKE PASSED', flush=True)
        finally:
            if cdp:
                cdp.sock.close()
            browser.terminate()
            server.terminate()
            for process in (browser, server):
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            app_log.close()
            chrome_log.close()


if __name__ == '__main__':
    run()
