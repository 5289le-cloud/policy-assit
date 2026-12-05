"""Private document storage and extractive passage search; no external AI calls."""
import io
import json
import logging
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import zipfile
from xml.etree import ElementTree

import backend

MAX_UPLOAD = 5 * 1024 * 1024
MAX_TEXT = 150000


def parser_python():
    # Embedded WSGI runtimes may set sys.executable to the server, not Python.
    candidates = [os.environ.get('POLICY_ASSIST_PYTHON'),
                  str(Path(__file__).resolve().parent / '.venv' / 'bin' / 'python'),
                  str(Path(sys.prefix) / 'bin' / 'python')]
    for candidate in candidates:
        if candidate and Path(candidate).is_file() and os.access(candidate, os.X_OK):
            return candidate
    return sys.executable


def extract_isolated(name, raw):
    """Bound parser runtime and isolate malformed uploads from the web worker."""
    if len(raw) > MAX_UPLOAD:
        raise ValueError('请选择不超过 5 MB 的文件')
    try:
        result = subprocess.run([parser_python(), str(Path(__file__).resolve()), name],
                                input=raw, capture_output=True, timeout=15)
        if result.returncode:
            # Do not log stderr: parsers can include private source fragments.
            logging.getLogger(__name__).warning('Document parser exited with status %s', result.returncode)
            raise ValueError('文档解析失败或资源不足，请拆分文件或转为 TXT')
        payload = json.loads(result.stdout)
        if 'error' in payload:
            raise ValueError(payload['error'])
        return payload['passages']
    except subprocess.TimeoutExpired:
        raise ValueError('文档解析超时，请拆分文件或转为 TXT') from None


def extract(name, raw):
    if not raw or len(raw) > MAX_UPLOAD:
        raise ValueError('请选择不超过 5 MB 的文件')
    suffix = Path(name).suffix.lower()
    units = []
    if suffix == '.txt':
        for encoding in ('utf-8-sig', 'utf-16', 'gb18030'):
            try:
                text = raw.decode(encoding)
                break
            except UnicodeError:
                continue
        else:
            raise ValueError('无法读取文本编码，请另存为 UTF-8 TXT')
        if '\x00' in text:
            raise ValueError('文件不是有效的文本')
        units = [('paragraph', i, p) for i, p in enumerate(text.splitlines(), 1) if p.strip()]
    elif suffix == '.docx':
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                info = z.getinfo('word/document.xml')
                if info.file_size > 2 * 1024 * 1024:
                    raise ValueError('文档内容过大，请拆分后上传')
                xml = z.read(info)
                if b'<!DOCTYPE' in xml or b'<!ENTITY' in xml:
                    raise ValueError('不支持此文档格式')
                root = ElementTree.fromstring(xml)
                ns = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
                units = [('paragraph', i, ''.join(p.itertext())) for i, p in enumerate(root.iter(ns + 'p'), 1)]
        except (zipfile.BadZipFile, KeyError, ElementTree.ParseError):
            raise ValueError('DOCX 文件损坏或格式不受支持') from None
    elif suffix == '.pdf':
        from pypdf import PdfReader
        try:
            reader = PdfReader(io.BytesIO(raw))
            if reader.is_encrypted:
                raise ValueError('请先解除 PDF 密码再上传')
            if len(reader.pages) > 40:
                raise ValueError('PDF 最多 40 页，请拆分后上传')
            for i, page in enumerate(reader.pages, 1):
                content = page.get_contents()
                if content is not None and len(content.get_data()) > 5 * 1024 * 1024:
                    raise ValueError('PDF 页面过大，请简化或转为 TXT')
                units.append(('page', i, page.extract_text() or ''))
        except ValueError:
            raise
        except Exception:
            raise ValueError('无法读取 PDF，请检查文件或转为 TXT') from None
    else:
        raise ValueError('仅支持 PDF、DOCX 和 TXT；旧版 DOC 请另存为 DOCX')
    if sum(len(p) for _, _, p in units) > MAX_TEXT:
        raise ValueError('文字超过 15 万字符，请拆分后上传')
    passages = []
    for kind, number, text in units:
        text = text.strip()
        for start in range(0, len(text), 700):
            passage = text[start:start + 700].strip()
            if passage:
                passages.append({'kind': kind, 'number': number, 'text': passage})
    if not passages:
        raise ValueError('未识别到文字。扫描 PDF 或图片请先进行文字识别（OCR）')
    return passages


def table(db):
    db.execute('CREATE TABLE IF NOT EXISTS documents (id TEXT PRIMARY KEY, owner TEXT NOT NULL, name TEXT NOT NULL, passages TEXT NOT NULL, created TEXT NOT NULL)')
    db.execute('CREATE INDEX IF NOT EXISTS documents_owner ON documents(owner)')


def save(owner, name, passages):
    name = name.replace('\\', '/').split('/')[-1][:180]
    record = {'id': secrets.token_hex(16), 'name': name, 'created': backend.now(), 'passages': passages}
    with backend.connect() as db:
        table(db)
        db.execute('BEGIN IMMEDIATE')
        if db.execute('SELECT COUNT(*) FROM documents WHERE owner=?', (owner,)).fetchone()[0] >= 10:
            raise ValueError('最多保存 10 篇文章，请删除旧文章后再上传')
        db.execute('INSERT INTO documents VALUES (?,?,?,?,?)', (record['id'], owner, name, json.dumps(passages), record['created']))
    return record


def list_documents(owner):
    with backend.connect() as db:
        table(db)
        return [dict(r) for r in db.execute('SELECT id,name,created FROM documents WHERE owner=? ORDER BY created DESC', (owner,))]


def get(owner, doc_id):
    with backend.connect() as db:
        table(db)
        row = db.execute('SELECT * FROM documents WHERE owner=? AND id=?', (owner, doc_id)).fetchone()
    if row is None:
        raise LookupError('未找到文章')
    return {'id': row['id'], 'name': row['name'], 'passages': json.loads(row['passages'])}


def delete(owner, doc_id):
    with backend.connect() as db:
        table(db)
        cursor = db.execute('DELETE FROM documents WHERE owner=? AND id=?', (owner, doc_id))
        if not cursor.rowcount:
            raise LookupError('未找到文章')
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ai_answers'").fetchone():
            db.execute('DELETE FROM ai_answers WHERE document_id=? AND owner=?', (doc_id, owner))


def search(document, question):
    if not isinstance(question, str) or not 2 <= len(question.strip()) <= 300:
        raise ValueError('请输入 2–300 字的问题或关键词')
    terms = set(re.findall(r'[a-z0-9]{2,}', question.lower())) - {'what', 'when', 'where', 'how', 'the', 'is', 'are', 'of', 'to', 'and', 'in'}
    for run in re.findall(r'[\u3400-\u9fff]+', question):
        terms.update(run[i:i + 2] for i in range(len(run) - 1))
    terms -= {'什么', '哪些', '如何', '文章', '文中', '请问', '是否', '的是'}
    matches = []
    for index, p in enumerate(document['passages']):
        text = p['text'].lower()
        score = sum(len(t) for t in terms if t in text)
        if score:
            matches.append((score, index, p))
    matches.sort(key=lambda item: (-item[0], item[1]))
    return {'question': question, 'name': document['name'], 'matches': [dict(p, index=i) for _, i, p in matches[:5]], 'method': 'keyword'}


if __name__ == '__main__':
    import resource
    def cap(kind, target):
        soft, hard = resource.getrlimit(kind)
        limits = [target] + [n for n in (soft, hard) if n != resource.RLIM_INFINITY]
        resource.setrlimit(kind, (min(limits), min(limits)))

    cap(resource.RLIMIT_CPU, 10)
    if sys.platform.startswith('linux'):
        cap(resource.RLIMIT_AS, 512 * 1024 * 1024)
    try:
        output = {'passages': extract(sys.argv[1], sys.stdin.buffer.read(MAX_UPLOAD + 1))}
    except (ValueError, MemoryError) as exc:
        output = {'error': str(exc) or '文档过大，请拆分后上传'}
    print(json.dumps(output))
