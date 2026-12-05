"""Policy-Assist business rules, immutable evidence and owner-scoped storage."""
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import re
import secrets
import sqlite3
import threading
from datetime import datetime, timezone
from localization import translate

ROOT = Path(__file__).resolve().parent
POLICIES = json.loads((ROOT / 'policies.json').read_text())
DB_PATH = Path(os.environ.get('POLICY_ASSIST_DB', ROOT / 'data' / 'policy.db'))
SCHEMA_LOCK = threading.Lock()

def now():
    return datetime.now(timezone.utc).isoformat()

@contextmanager
def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    try:
        with SCHEMA_LOCK, db:
            db.execute('CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, payload TEXT NOT NULL, saved INTEGER DEFAULT 0, updated TEXT NOT NULL, owner TEXT NOT NULL)')
            columns = {row['name'] for row in db.execute('PRAGMA table_info(sessions)')}
            if 'owner' not in columns:
                # Older single-user rows are preserved, never assigned to a visitor.
                db.execute("ALTER TABLE sessions ADD COLUMN owner TEXT NOT NULL DEFAULT 'legacy-local'")
            db.execute('CREATE INDEX IF NOT EXISTS sessions_owner_saved ON sessions(owner, saved, updated)')
        with db:
            yield db
    finally:
        db.close()


def persist(session, saved=None, *, owner):
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        old = db.execute('SELECT owner, saved FROM sessions WHERE id=?', (session['id'],)).fetchone()
        if old and old['owner'] != owner:
            raise LookupError('未找到核查记录')
        flag = int(saved) if saved is not None else (old['saved'] if old else 0)
        db.execute('INSERT OR REPLACE INTO sessions (id, payload, saved, updated, owner) VALUES (?,?,?,?,?)',
                   (session['id'], json.dumps(session, ensure_ascii=False), flag, now(), owner))
    return session


def get_session(sid, *, owner):
    with connect() as db:
        row = db.execute('SELECT payload FROM sessions WHERE id=? AND owner=?', (sid, owner)).fetchone()
    if not row:
        raise LookupError('未找到核查记录')
    return json.loads(row['payload'])


def list_reviews(owner):
    with connect() as db:
        rows = db.execute('SELECT payload FROM sessions WHERE owner=? AND saved=1 ORDER BY updated DESC', (owner,)).fetchall()
    return [json.loads(row['payload']) for row in rows]


def update_session(sid, owner, *, source=None, save=False):
    # Read and write in one transaction so simultaneous source views cannot
    # overwrite each other or lose a concurrent save.
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT payload, saved FROM sessions WHERE id=? AND owner=?', (sid, owner)).fetchone()
        if not row:
            raise LookupError('未找到核查记录')
        session = json.loads(row['payload'])
        if not save:
            if source not in [item['id'] for item in session['sources']]:
                raise ValueError('来源不属于本次核查')
            if source not in session['opened_sources']:
                session['opened_sources'].append(source)
        db.execute('UPDATE sessions SET payload=?, saved=?, updated=? WHERE id=? AND owner=?',
                   (json.dumps(session, ensure_ascii=False), 1 if save else row['saved'], now(), sid, owner))
    return session


def evaluate(data):
    question = data.get('question', '')
    if not isinstance(question, str) or not 2 <= len(question.strip()) <= 1000:
        raise ValueError('请输入 2–1000 字的问题')
    grad = bool(re.search(r'毕业|学分|graduat|credit', question, re.I))
    exchange = bool(re.search(r'交换|交流|exchange|ielts|雅思', question, re.I))
    if grad == exchange:
        raise ValueError('请一次询问一个场景：毕业学分要求，或海外交换资格。其他政策尚未接入。')
    kind = 'graduation' if grad else 'exchange'
    p = data.get('profile')
    if not isinstance(p, dict):
        raise ValueError('请确认学生信息')
    if p.get('degree') not in ['硕士', '本科', '其他'] or p.get('programme') not in ['计算机科学', '其他专业']:
        raise ValueError('请选择学位和专业')
    if type(p.get('intake')) is not int or not 2000 <= p['intake'] <= 2100:
        raise ValueError('入学年份无效')
    limits = {'credits':(0,300),'gpa':(0,4), **{k:(0,9) for k in ['overall','listening','reading','speaking','writing']}}
    clean = {k:p[k] for k in ['degree','programme','intake']}
    for key, (lo, hi) in limits.items():
        v = p.get(key)
        if v in (None, ''):
            clean[key] = None
        elif type(v) not in (int,float) or not math.isfinite(v) or not lo <= v <= hi:
            raise ValueError(f'{key} 必须在 {lo}–{hi} 范围内')
        else:
            clean[key] = v
    for key in ['required_course','project']:
        if p.get(key) not in [None,'yes','no','unknown']:
            raise ValueError('课程或项目状态无效')
        clean[key] = p.get(key, 'unknown')
    clean['language_exempt'] = p.get('language_exempt') is True
    checks = []
    def add(label, value, requirement, status, sources):
        checks.append(dict(label=label, value=value, requirement=requirement, status=status, sources=sources))
    def threshold(label,key,target,sources):
        v = clean[key]
        add(label, '未提供' if v is None else str(v), f'至少 {target}', 'missing' if v is None else ('met' if v >= target else 'unmet'), sources)
    scope = (2024 <= clean['intake'] <= 2026 and clean['degree'] in ['本科','硕士'])
    if grad:
        scope = scope and clean['degree'] == '硕士' and clean['programme'] == '计算机科学'
    add('政策适用范围', f"{clean['intake']} 级 · {clean['degree']} · {clean['programme']}", '与当前示例政策范围一致', 'met' if scope else 'unresolved', ['grad-general' if grad else 'exchange-general'])
    if grad:
        threshold('已获批准的毕业学分','credits',30,['grad-general'])
        for key,label in [('required_course','研究方法必修课'),('project','毕业项目')]:
            v=clean[key]
            add(label, {'yes':'已完成','no':'未完成'}.get(v,'未提供'), '须完成并通过', {'yes':'met','no':'unmet'}.get(v,'missing'), ['grad-programme'])
    else:
        threshold('平均绩点 GPA','gpa',3.0,['exchange-general'])
        if clean['language_exempt']:
            add('语言豁免资格','申请不适用语言要求','须取得接收院校书面确认','unresolved',['exchange-host'])
        else:
            threshold('雅思总分','overall',6.5,['exchange-general','exchange-host'])
            for key,label in [('listening','听力'),('reading','阅读'),('speaking','口语'),('writing','写作')]:
                threshold('雅思'+label,key,6.5,['exchange-host'])
        add('单项分数政策差异','校级 6.0 / 接收院校 6.5','按接收院校 6.5 作临时对照；须确认项目适用性','unresolved',['exchange-general','exchange-host'])
        add('申请窗口与名额','尚未核实','向国际交流处核对当轮正式通知','unresolved',['exchange-general'])
    if any(c['status']=='missing' for c in checks) and data.get('acknowledge_missing') is not True:
        raise ValueError('仍有必需信息未提供，请补充，或勾选确认后继续不完整核查')
    if not scope:
        for c in checks[1:]:
            if c['status'] in ['met','unmet']:
                c['status']='unresolved'
        conclusion='当前示例政策不覆盖你的学生背景，无法判断资格。'
    elif any(c['status']=='unmet' for c in checks):
        conclusion='部分已填写信息未达到示例要求，请查看具体条件。'
    elif any(c['status'] in ['missing','unresolved'] for c in checks):
        conclusion='目前还不能确认资格：仍有缺失信息或待核实条件。'
    else:
        conclusion='已填写条件符合示例要求；仍需核验来源并由学院确认。'
    return dict(id=secrets.token_hex(12), question=question.strip(), kind=kind, profile=clean, checks=checks, conclusion=conclusion, created_at=now(), opened_sources=[], sources=[s for s in POLICIES if s['kind']==kind], disclaimer='教学演示：政策与学生数据为示例，不构成官方资格决定。')

def summary(s, language='zh-CN'):
    if s.get('kind') == 'document':
        from document_reviews import export
        return export(s, language)
    if language == 'en':
        return english_summary(s)
    p = s['profile']
    lines=['Policy-Assist 核查摘要',s['disclaimer'],'',s['question'],s['conclusion'],f"核查时间：{s['created_at']}",f"记录编号：{s['id']}",f"学生背景：{p['intake']} 级 · {p['degree']} · {p['programme']}",'']
    labels={'met':'满足','unmet':'不满足','missing':'未提供','unresolved':'待确认'}
    for c in s['checks']:
        lines.append(f"[{labels[c['status']]}] {c['label']}：{c['value']}；要求：{c['requirement']}；来源：{', '.join(c['sources'])}")
    lines += ['', '仍需跟进：']
    pending = [c for c in s['checks'] if c['status'] in ['missing', 'unresolved']]
    lines += [f"- {c['label']}：{c['requirement']}" for c in pending] or ['- 已填写条件完成对照，最终资格仍须由学院确认。']
    lines += ['联系：' + ('所在学院教务老师，核对培养方案、学分及课程完成情况。' if s['kind'] == 'graduation' else '国际交流处，确认项目适用性、语言要求、申请窗口与名额。')]
    lines += ['', '来源（已打开不等于已由官方核实）：']
    for src in s['sources']:
        lines += [f"{src['id']} | {src['title']} | {src['filename']} | {src['issuer']} | 版本 {src['version']} | 生效 {src['effective']} | {src['scope']} | {'已打开' if src['id'] in s['opened_sources'] else '未打开'} | 示例来源，未经官方认证",src['text'],'']
    return '\n'.join(lines + ai_summary(s))


def ai_summary(s):
    answer = s.get('ai_answer')
    if not answer:
        return []
    lines = ['', 'AI · 辅助回答 / Assisted answer (verify original sources)', answer['interpretation']]
    lines += ['User background / 问题中的背景：' + q for q in answer.get('user_facts', [])]
    for claim in answer['claims']:
        lines.append(claim['text'] + ' [' + ', '.join(str(i + 1) for i in claim['source_indices']) + ']')
    lines += answer['missing_information']
    lines += [f"[{p['index'] + 1}] {p['text']}" for p in answer['sources']]
    return lines


def english_summary(s):
    """Localize labels and sample content, never rewrite the user's question.

    Source snapshots remain intact; English passages are explicitly translations
    and the original Chinese is included alongside them for verification.
    """
    p = s['profile']
    lines = ['Policy-Assist Review Summary', translate(s['disclaimer']), '',
             'Question (as entered): ' + s['question'], translate(s['conclusion']),
             'Checked at (UTC): ' + s['created_at'], 'Review ID: ' + s['id'],
             f"Profile: {p['intake']} intake · {translate(p['degree'])} · {translate(p['programme'])}", '']
    statuses = {'met': 'Met', 'unmet': 'Not met', 'missing': 'Not provided', 'unresolved': 'Unresolved'}
    for c in s['checks']:
        lines.append(f"[{statuses[c['status']]}] {translate(c['label'])}: {translate(c['value'])}; Requirement: {translate(c['requirement'])}; Sources: {', '.join(c['sources'])}")
    lines += ['', 'Follow-up items:']
    pending = [c for c in s['checks'] if c['status'] in ['missing', 'unresolved']]
    lines += [f"- {translate(c['label'])}: {translate(c['requirement'])}" for c in pending] or ['- Provided details have been checked. Your school must still confirm final eligibility.']
    lines += ['Contact: ' + ('Your school academic office to confirm courses, credits and graduation eligibility.' if s['kind'] == 'graduation' else 'The international office to confirm programme scope, language requirements, application dates and places.'), '', 'Sources (opened does not mean officially verified):']
    for src in s['sources']:
        lines += [f"{src['id']} | {translate(src['title'])} | {src['filename']} | {translate(src['issuer'])} | Version {src['version']} | Effective {src['effective']} | {translate(src['scope'])} | {'Opened' if src['id'] in s['opened_sources'] else 'Not opened'} | Sample source, not officially verified",
                  'English reference translation (refer to the Chinese original):', translate(src['text']),
                  'Original passage (Chinese):', src['text'], '']
    return '\n'.join(lines + ai_summary(s))


if __name__ == '__main__':
    # Retain the familiar local command, using the same production server.
    from server import main
    main()
