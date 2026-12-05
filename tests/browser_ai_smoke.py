"""Real browser + local fake model; no external AI requests or charges."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request, urlopen

from browser_smoke import CDP, CHROME, ROOT, ARTIFACTS, free_port, wait_for


class Model(BaseHTTPRequestHandler):
    calls = 0
    def log_message(self, *args):
        pass

    def do_POST(self):
        Model.calls += 1
        payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        data = json.loads(payload['messages'][1]['content'])
        index = data['passages'][0]['index']
        conditions = [{'label':'至少完成 30 学分','source_indices':[index]},
                      {'label':'须有指导教师','source_indices':[index]}]
        raw = json.dumps({'choices':[{'finish_reason':'stop','message':{'content':json.dumps({'conditions':conditions})}}]}).encode()
        self.send_response(200); self.send_header('Content-Type','application/json'); self.end_headers(); self.wfile.write(raw)


def run():
    ARTIFACTS.mkdir(exist_ok=True)
    model = ThreadingHTTPServer(('127.0.0.1',0), Model)
    threading.Thread(target=model.serve_forever, daemon=True).start()
    processes=[]; cdp=None
    try:
        with tempfile.TemporaryDirectory(prefix='policy-ai-browser-') as temp:
            port, debug = free_port(), free_port()
            env={**os.environ,'POLICY_ASSIST_DB':str(Path(temp)/'test.db'), 'APP_ENV':'development',
                 'AI_ENABLED':'1','AI_BASE_URL':f'http://127.0.0.1:{model.server_port}',
                 'AI_API_KEY':'local-test-only','AI_MODEL':'test','AI_USER_DAILY_LIMIT':'10','AI_GLOBAL_DAILY_LIMIT':'100'}
            with open(Path(temp)/'process.log','w') as log:
                try:
                    server=subprocess.Popen([sys.executable,str(ROOT/'server.py'),'--port',str(port)],env=env,stdout=log,stderr=log); processes.append(server)
                    wait_for(lambda:urlopen(f'http://127.0.0.1:{port}/api/health').status==200,'server')
                    chrome=subprocess.Popen([CHROME,'--headless=new','--disable-gpu','--no-first-run','--no-default-browser-check',f'--remote-debugging-port={debug}',f'--user-data-dir={temp}/chrome','about:blank'],stdout=log,stderr=log); processes.append(chrome)
                    base=f'http://127.0.0.1:{debug}'
                    wait_for(lambda:urlopen(base+'/json/version').status==200,'debugger')
                    with urlopen(Request(base+'/json/new?about:blank',method='PUT')) as r:
                        cdp=CDP(json.load(r)['webSocketDebuggerUrl'])
                    cdp.call('Runtime.enable'); cdp.call('Page.enable')
                    cdp.call('Emulation.setDeviceMetricsOverride',dict(width=1280,height=900,deviceScaleFactor=1,mobile=False))
                    cdp.call('Page.navigate',{'url':f'http://127.0.0.1:{port}'})
                    cdp.click('[data-source-choice=document]')
                    cdp.fill('#question','申请学分条件是什么？')
                    cdp.js("""(() => {const dt=new DataTransfer();dt.items.add(new File(['申请条件：须完成30学分，并获得指导教师同意。'], 'guide.txt',{type:'text/plain'}));document.querySelector('#review-file').files=dt.files;})()""")
                    cdp.click('#question-form [type=submit]'); cdp.wait('!!document.querySelector("#generate-ai")')
                    cdp.click('[name=passages]'); cdp.fill('[name=background]','我有32学分。')
                    cdp.click('#generate-ai')
                    assert Model.calls==0
                    cdp.click('#ai-consent'); cdp.click('#generate-ai')
                    cdp.wait('!!document.querySelector("#ai-confirm")')
                    cdp.fill('[data-ai-label="0"]','已批准的学分至少为30')
                    cdp.click('#document-background [type=submit]')
                    assert not cdp.js('!!document.querySelector("#document-check-form")')
                    cdp.click('[data-language=en]')
                    assert cdp.js('document.querySelector("[data-ai-label]").value')=='已批准的学分至少为30'
                    cdp.click('[data-language="zh-CN"]')
                    cdp.screenshot('ai-draft-desktop.png')
                    cdp.call('Emulation.setDeviceMetricsOverride',dict(width=390,height=844,deviceScaleFactor=1,mobile=True))
                    assert cdp.js('document.documentElement.scrollWidth <= innerWidth')
                    cdp.screenshot('ai-draft-mobile.png')
                    # Changing evidence invalidates a previous draft without losing background.
                    cdp.click('[name=passages]'); assert not cdp.js('!!document.querySelector("#ai-confirm")')
                    cdp.click('[name=passages]'); cdp.click('#generate-ai'); cdp.wait('!!document.querySelector("#ai-confirm")')
                    cdp.click('#discard-ai'); assert not cdp.js('!!document.querySelector("#ai-confirm")')
                    cdp.click('#generate-ai'); cdp.wait('!!document.querySelector("#ai-confirm")')
                    cdp.fill('[data-ai-label="0"]','已批准的学分至少为30')
                    cdp.click('[name=ai-keep][value="1"]')
                    cdp.click('#ai-confirm'); cdp.click('#document-background [type=submit]')
                    cdp.wait('!!document.querySelector("#document-check-form")')
                    assert cdp.js('document.querySelectorAll("[data-check]").length')==1
                    assert cdp.js('document.querySelector("legend").textContent')=='已批准的学分至少为30'
                    cdp.fill('[name=value-0]','32学分'); cdp.fill('[name=reason-0]','32大于30'); cdp.fill('[name=status-0]','met'); cdp.click('[name=scope]')
                    cdp.click('[data-action=source]'); cdp.wait('document.querySelector("#source-record-status")?.textContent.includes("已")'); cdp.click('[data-action=close-source]')
                    cdp.click('#document-check-form [type=submit]'); cdp.wait('!!document.querySelector("[data-action=save]")')
                    cdp.click('[data-action=save]'); cdp.wait('document.querySelector(".page-title")?.textContent.includes("已保存")')
                    sid=cdp.js('location.hash.split("/")[1]')
                    exported=cdp.js(f'(async()=>await (await fetch("/api/sessions/{sid}/export?lang=en")).text())()')
                    assert 'AI-assisted' in exported and '申请条件：' in exported
                    assert not cdp.errors,cdp.errors
                    print('AI BROWSER SMOKE PASSED: consent, editable drafts, citations, invalidation, fallback, mobile, bilingual, review and export',flush=True)
                finally:
                    if cdp: cdp.sock.close()
                    for process in processes:
                        process.terminate()
                    for process in processes:
                        try: process.wait(timeout=10)
                        except subprocess.TimeoutExpired: process.kill(); process.wait()
    finally:
        model.shutdown(); model.server_close()


if __name__=='__main__':
    run()
