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
        result = {'conditions':conditions}
        if 'partial_document' in data:
            result = {'interpretation':'你想了解申请所需学分及其他条件。','status':'answered','claims':[{'text':'文稿要求至少30学分，并获得指导教师同意。','source_indices':[index]}],'missing_information':[]}
        if 'partial_document' in data:
            if '我有32学分' in data['question']:
                result['user_facts'] = [{'text':'学分为32', 'quote':'我有32学分'}, {'text':'不可靠背景', 'quote':'不在问题中的原句'}]
            elif '2024' in data['question']:
                result['user_facts'] = ['2024级计算机科学硕士']
                result['profile_fields'] = [
                    {'field':'intake','value':2024,'quote':'2024'},
                    {'field':'degree','value':'硕士','quote':'硕士'},
                    {'field':'programme','value':'计算机科学','quote':'计算机科学'}]
        if 'confirmed_background' in data:
            result = {'conditions':[
                {'label':'至少完成30学分','source_indices':[index], 'value':'32学分',
                 'reason':'32学分达到30学分门槛','status':'met','user_quotes':['我有32学分']},
                {'label':'获得指导教师同意','source_indices':[index], 'value':'',
                 'reason':'尚未提供指导教师同意情况','status':'missing','user_quotes':[]}]}
        if data.get('response_language') == 'English':
            if 'partial_document' in data:
                result.update(interpretation='You want to check the application requirements.',
                    claims=[{'text':'The document requires 30 credits and supervisor consent.','source_indices':[index]}],
                    user_facts=[{'text':'You have 32 credits.','quote':'我有32学分'}])
            elif 'confirmed_background' in data:
                result = {'conditions':[{'label':'At least 30 credits','source_indices':[index],
                    'value':'32 credits','reason':'32 meets the requirement of 30 credits.',
                    'status':'met','user_quotes':['我有32学分']}]}
        raw = json.dumps({'choices':[{'finish_reason':'stop','message':{'content':json.dumps(result)}}]}).encode()
        self.send_response(200); self.send_header('Content-Type','application/json'); self.end_headers(); self.wfile.write(raw)


def run():
    ARTIFACTS.mkdir(exist_ok=True)
    model = ThreadingHTTPServer(('127.0.0.1',0), Model)
    threading.Thread(target=model.serve_forever, daemon=True).start()
    processes=[]; cdp=None
    try:
        with tempfile.TemporaryDirectory(prefix='policy-ai-browser-') as temp:
            port, debug = free_port(), free_port()
            env={**os.environ, 'POLICY_ASSIST_LOAD_ENV':'0','POLICY_ASSIST_DB':str(Path(temp)/'test.db'), 'APP_ENV':'development',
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
                    untranslated = {}
                    def audit_english(label):
                        cdp.click('[data-language=en]')
                        cdp.js('I18n.apply()')
                        found = cdp.js(r'''(() => {
                            const out=[]; const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
                            let n; while(n=w.nextNode()) {
                                if(n.parentElement.closest('[data-no-translate], [hidden], script, style, textarea')) continue;
                                if(/[\u3400-\u9fff]/.test(n.nodeValue)) out.push(n.nodeValue.trim());
                            }
                            document.querySelectorAll('[aria-label],[placeholder],[title]').forEach(el=>{
                                if(el.closest('[data-no-translate],[hidden]')) return;
                                ['aria-label','placeholder','title'].forEach(k=>{const v=el.getAttribute(k);if(v && /[\u3400-\u9fff]/.test(v)) out.push(v);});
                            });
                            return [...new Set(out)];
                        })()''')
                        if found: untranslated[label] = found
                        cdp.click('[data-language="zh-CN"]')

                    cdp.call('Emulation.setDeviceMetricsOverride',dict(width=1280,height=900,deviceScaleFactor=1,mobile=False))
                    cdp.call('Page.navigate',{'url':f'http://127.0.0.1:{port}'})
                    cdp.click('[data-source-choice=document]')
                    cdp.click('[data-language=en]')
                    cdp.js('I18n.apply()')
                    assert cdp.js('document.querySelector("#choose-review-file").textContent') == 'Choose file'
                    assert cdp.js('document.querySelector("#review-file-name").textContent') == 'No file selected'
                    assert cdp.js('document.querySelector("#review-file").hidden')
                    cdp.js("""(() => {const dt=new DataTransfer();dt.items.add(new File(['test'], '我的文章.txt'));const input=document.querySelector('#review-file');input.files=dt.files;input.dispatchEvent(new Event('change'));})()""")
                    assert cdp.js('document.querySelector("#review-file-name").textContent') == '我的文章.txt'
                    cdp.click('[data-language="zh-CN"]')
                    assert cdp.js('document.querySelector("#review-file-name").textContent') == '我的文章.txt'
                    cdp.js("document.querySelector('#review-document').dispatchEvent(new Event('change'))")
                    assert cdp.js('document.querySelector("#review-file-name").textContent') == '未选择文件'
                    assert cdp.js('document.querySelector("#review-file").files.length') == 0
                    audit_english('file picker reset')
                    cdp.fill('#question','我有32学分，申请学分条件是什么？')
                    cdp.js("""(() => {const dt=new DataTransfer();dt.items.add(new File(['申请条件：须完成30学分，并获得指导教师同意。'], 'guide.txt',{type:'text/plain'}));document.querySelector('#review-file').files=dt.files;})()""")
                    cdp.click('#use-ai-answer')
                    cdp.click('#question-form [type=submit]'); cdp.wait('!!document.querySelector("#document-background")')
                    assert cdp.js('document.querySelector(".ai-answer").textContent.includes("文稿要求至少30学分")')
                    assert not cdp.js('!!document.querySelector("[name=passages]")')
                    assert not cdp.js('!!document.querySelector("#browse-review-evidence")')
                    assert cdp.js('document.querySelector("[name=background]").value') == '学分为32'
                    assert cdp.js('document.querySelector("#main").textContent.includes("部分背景未能可靠对应")')
                    audit_english('AI background and citations')
                    assert Model.calls == 1
                    cdp.click('[data-language=en]')
                    assert cdp.js('document.querySelector("[name=background]").value') == '学分为32'
                    cdp.click('[data-language="zh-CN"]')
                    cdp.screenshot('ai-auto-evidence-desktop.png')
                    cdp.call('Emulation.setDeviceMetricsOverride',dict(width=390,height=844,deviceScaleFactor=1,mobile=True))
                    assert cdp.js('document.documentElement.scrollWidth <= innerWidth')
                    cdp.screenshot('ai-auto-evidence-mobile.png')
                    cdp.click('#document-background [type=submit]')
                    cdp.wait('!!document.querySelector("#document-check-form")')
                    assert cdp.js('document.querySelectorAll("[data-check]").length') == 2
                    assert cdp.js('document.querySelector("[name=value-0]").value') == '32学分'
                    assert cdp.js('document.querySelector("[name=status-0]").value') == 'met'
                    assert cdp.js('document.querySelector("[name=status-1]").value') == 'missing'
                    assert cdp.js('document.querySelector("[name=reason-0]").value').startswith('32学分')
                    audit_english('AI condition cards')
                    cdp.fill('[name=value-0]','32学分'); cdp.fill('[name=reason-0]','32大于30'); cdp.fill('[name=status-0]','met')
                    cdp.click('[data-confirm-check]')
                    assert cdp.js('document.querySelector("[data-check]").dataset.confirmed') == 'true'
                    cdp.fill('[name=reason-0]','32大于30，确认学分要求')
                    assert cdp.js('document.querySelector("[data-check]").dataset.confirmed') == 'false'
                    cdp.click('#confirm-all-checks')
                    assert cdp.js('document.querySelectorAll("[data-confirmed=true]").length') == 2
                    audit_english('confirmed AI cards')
                    cdp.screenshot('ai-confirm-mobile.png')
                    cdp.call('Emulation.setDeviceMetricsOverride',dict(width=1280,height=900,deviceScaleFactor=1,mobile=False))
                    cdp.screenshot('ai-confirm-desktop.png')
                    cdp.click('#document-check-form [type=submit]'); cdp.wait('!!document.querySelector("[data-action=save]")')
                    cdp.click('[data-action=save]'); cdp.wait('document.querySelector(".page-title")?.textContent.includes("已保存")')
                    audit_english('saved AI summary')
                    sid=cdp.js('location.hash.split("/")[1]')
                    exported=cdp.js(f'(async()=>await (await fetch("/api/sessions/{sid}/export?lang=en")).text())()')
                    assert 'User confirmed: True' in exported
                    assert '申请条件：' in exported
                    cdp.screenshot('ai-summary-desktop.png')
                    cdp.call('Emulation.setDeviceMetricsOverride',dict(width=390,height=844,deviceScaleFactor=1,mobile=True))
                    assert cdp.js('document.documentElement.scrollWidth <= innerWidth')
                    cdp.screenshot('ai-summary-mobile.png')
                    assert 'AI document answer' in exported and '文稿要求至少30学分' in exported
                    # Both sample cards share the AI flow; unknown fields remain empty.
                    for kind in ['graduation', 'exchange']:
                        cdp.js("location.hash='home'")
                        cdp.wait('!!document.querySelector("#question-form")')
                        cdp.click(f'[data-action=example][data-kind={kind}]')
                        cdp.click('#use-ai-answer')
                        cdp.click('#question-form [type=submit]')
                        cdp.wait('!!document.querySelector("#profile-form")')
                        assert cdp.js('document.querySelector("[name=intake]").value') == '2024'
                        assert cdp.js('document.querySelector("[name=degree]").value') == '硕士'
                        audit_english('sample AI background '+kind)
                        field = 'credits' if kind == 'graduation' else 'gpa'
                        assert cdp.js(f'document.querySelector("[name={field}]").value') == ''
                        assert cdp.js('document.querySelector(".ai-answer") !== null')
                        cdp.click('[name=acknowledge_missing]')
                        cdp.click('#profile-form [type=submit]')
                        cdp.wait('location.hash.startsWith("#result/")')
                        assert cdp.js('document.querySelector(".ai-answer") !== null')
                    # English UI controls model output even when the question and source are Chinese.
                    cdp.js("location.hash='home'")
                    cdp.wait('!!document.querySelector("#question-form")')
                    cdp.click('[data-language=en]'); cdp.click('[data-source-choice=document]')
                    cdp.wait('document.querySelector("#review-document").value !== ""')
                    cdp.fill('#question','我有32学分，申请学分条件是什么？')
                    cdp.click('#use-ai-answer'); cdp.click('#question-form [type=submit]')
                    cdp.wait('!!document.querySelector("#document-background")')
                    assert cdp.js('document.querySelector(".ai-answer").textContent.includes("The document requires")')
                    assert cdp.js('document.querySelector("[name=background]").value') == 'You have 32 credits.'
                    cdp.click('#document-background [type=submit]')
                    cdp.wait('!!document.querySelector("#document-check-form")')
                    assert cdp.js('document.querySelector("[name=reason-0]").value').startswith('32 meets')
                    cdp.click('#confirm-all-checks')
                    cdp.screenshot('ai-review-english.png')
                    audit_english('English model review')
                    cdp.click('[data-language=en]')
                    cdp.click('#document-check-form [type=submit]')
                    cdp.wait('!!document.querySelector("[data-action=save]")')
                    audit_english('English model summary')
                    cdp.click('[data-language=en]')
                    cdp.js("toast('AI 响应超时，请稍后重试；长文可缩短后再试')")
                    audit_english('AI error message')
                    assert not untranslated, untranslated
                    assert not cdp.errors,cdp.errors
                    print('AI BROWSER SMOKE PASSED: automatic AI evidence, background prefill, sample AI, saved answers, mobile, bilingual, review and export',flush=True)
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
