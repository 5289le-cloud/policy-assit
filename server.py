"""Flask routes and Waitress entry point for local and Render deployment."""
import argparse
from datetime import timedelta
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets

from flask import Flask, jsonify, request, session, send_file
from werkzeug.exceptions import HTTPException

import backend
import documents
import document_reviews
import ai_service
from itsdangerous import URLSafeTimedSerializer, BadSignature


def load_secret(production):
    configured = os.environ.get('SECRET_KEY', '')
    if configured:
        if len(configured) < 32:
            raise RuntimeError('SECRET_KEY must contain at least 32 characters.')
        return configured
    if production:
        raise RuntimeError('Production requires a persistent SECRET_KEY environment variable.')
    # Persist the local signing key so browser identities survive server restarts.
    path = backend.DB_PATH.parent / 'session.secret'
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return path.read_text().strip()
    with os.fdopen(fd, 'w') as stream:
        value = secrets.token_urlsafe(48)
        stream.write(value)
    return value


def create_app(test_config=None):
    production = os.environ.get('APP_ENV') == 'production' or os.environ.get('RENDER') == 'true'
    app = Flask(__name__, static_folder=None)
    overrides = test_config or {}
    app.config.update(
        SECRET_KEY=overrides.get('SECRET_KEY') or load_secret(production),
        MAX_CONTENT_LENGTH=32768,
        SESSION_COOKIE_NAME='__Host-policy_visitor' if production else 'policy_visitor',
        SESSION_COOKIE_SECURE=production,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax',
        SESSION_COOKIE_PATH='/',
        PERMANENT_SESSION_LIFETIME=timedelta(days=180),
        SESSION_REFRESH_EACH_REQUEST=True,
        JSON_SORT_KEYS=False,
        PRODUCTION=production,
    )
    hosts = [host.strip() for host in os.environ.get('ALLOWED_HOSTS', '').split(',') if host.strip()]
    if os.environ.get('RENDER_EXTERNAL_HOSTNAME'):
        hosts.append(os.environ['RENDER_EXTERNAL_HOSTNAME'])
    app.config['TRUSTED_HOSTS'] = hosts or (['localhost', '127.0.0.1', '[::1]'] if not production else [])
    app.config.update(overrides)
    if production and not app.config['TRUSTED_HOSTS']:
        raise RuntimeError('Set ALLOWED_HOSTS or RENDER_EXTERNAL_HOSTNAME in production.')
    app.json.ensure_ascii = False
    with backend.connect() as db:
        db.execute('PRAGMA journal_mode=WAL')

    def visitor():
        owner = session.get('visitor')
        return owner if isinstance(owner, str) and re.fullmatch(r'[a-f0-9]{64}', owner) else None

    def token_for(owner):
        return hmac.new(app.secret_key.encode(), ('csrf:' + owner).encode(), hashlib.sha256).hexdigest()

    def error(message, status):
        return jsonify(error=message), status

    @app.before_request
    def protect_api():
        if request.path == '/api/documents' and request.method == 'POST':
            request.max_content_length = documents.MAX_UPLOAD + 65536
        elif request.path.endswith('/verify-document') and request.method == 'POST':
            request.max_content_length = 131072
        if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
            owner = visitor()
            supplied = request.headers.get('X-CSRF-Token', '')
            if not owner or not hmac.compare_digest(supplied, token_for(owner)):
                return error('浏览器身份已失效，请刷新页面后重试', 403)
        if request.path.startswith('/api/') and request.path not in ('/api/bootstrap', '/api/health'):
            if not visitor():
                return error('浏览器身份已失效，请刷新页面后重试', 401)

    @app.after_request
    def headers(response):
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        if app.config['PRODUCTION']:
            response.headers['Strict-Transport-Security'] = 'max-age=31536000'
        return response

    @app.get('/api/health')
    def health():
        with backend.connect() as db:
            db.execute('SELECT 1').fetchone()
        return jsonify(status='ok')

    @app.get('/api/bootstrap')
    def bootstrap():
        if not visitor():
            session.clear()
            session['visitor'] = secrets.token_hex(32)
        session.permanent = True
        return jsonify(token=token_for(visitor()), policies=backend.POLICIES, ai=ai_service.public_config())

    @app.get('/api/reviews')
    def reviews():
        return jsonify(backend.list_reviews(visitor()))

    @app.get('/api/sessions/<sid>')
    def read_session(sid):
        return jsonify(backend.get_session(sid, owner=visitor()))

    @app.get('/api/sessions/<sid>/export')
    def export(sid):
        review = backend.get_session(sid, owner=visitor())
        language = 'en' if request.args.get('lang') == 'en' else 'zh-CN'
        return app.response_class(backend.summary(review, language), mimetype='text/plain', headers={
            'Content-Disposition': 'attachment; filename="policy-review.txt"',
            'Content-Language': language,
        })

    def body():
        if not request.content_length:
            raise ValueError('请求大小无效')
        # Strictly reject malformed JSON, including invalid UTF-8 and NaN/Infinity.
        def invalid_constant(value):
            raise ValueError('请求内容无效')
        data = json.loads(request.get_data(), parse_constant=invalid_constant)
        if not isinstance(data, dict):
            raise ValueError('请求必须是对象')
        return data

    @app.get('/api/documents')
    def document_list():
        return jsonify(documents.list_documents(visitor()))

    @app.post('/api/documents')
    def document_upload():
        uploaded = request.files.get('file')
        if uploaded is None or not uploaded.filename:
            raise ValueError('请选择文章文件')
        passages = documents.extract_isolated(uploaded.filename, uploaded.read(documents.MAX_UPLOAD + 1))
        record = documents.save(visitor(), uploaded.filename, passages)
        return jsonify(id=record['id'], name=record['name']), 201

    @app.get('/api/documents/<doc_id>')
    def document_read(doc_id):
        return jsonify(documents.get(visitor(), doc_id))

    @app.post('/api/documents/<doc_id>/search')
    def document_search(doc_id):
        record = documents.get(visitor(), doc_id)
        return jsonify(documents.search(record, body().get('question')))

    @app.post('/api/documents/<doc_id>/review')
    def document_review_start(doc_id):
        data = body()
        if 'conditions' in data:
            if data.get('ai_confirmed') is not True:
                raise ValueError('请先确认 AI 整理的条件，或改用手动核查')
            if not isinstance(data.get('draft_token'), str):
                raise ValueError('AI 草稿已失效，请重新生成或使用手动核查')
            try:
                signed = URLSafeTimedSerializer(app.secret_key, salt='ai-draft').loads(data.get('draft_token', ''), max_age=3600)
                if (signed['owner'] != visitor() or signed['doc_id'] != doc_id
                        or signed['question'] != data.get('question') or signed['passages'] != data.get('passages')):
                    raise ValueError('AI 草稿与当前材料不一致，请重新生成')
            except BadSignature:
                raise ValueError('AI 草稿已失效，请重新生成或使用手动核查') from None
        return jsonify(document_reviews.start(visitor(), doc_id, data)), 201

    @app.post('/api/documents/<doc_id>/ai-answer')
    def document_ai_answer(doc_id):
        document = documents.get(visitor(), doc_id)
        data = body()
        if data.get('consent') is not True:
            raise ValueError('请先同意将问题与文稿内容发送给 AI 服务')
        question = document_reviews.text(data.get('question'), '请输入核查问题', 300)
        return jsonify(ai_service.answer_question(visitor(), question, document, data.get('language')))

    @app.post('/api/documents/<doc_id>/ai-draft')
    def document_ai_draft(doc_id):
        document = documents.get(visitor(), doc_id)
        data = body()
        if data.get('consent') is not True:
            raise ValueError('请先同意发送问题和所选原文给 AI 服务')
        question = document_reviews.text(data.get('question'), '请输入核查问题', 300)
        indices = document_reviews.validate_indices(document, data.get('passages'))
        conditions = ai_service.draft(visitor(), question, document, indices, data.get('language'))
        token = URLSafeTimedSerializer(app.secret_key, salt='ai-draft').dumps(
            {'owner': visitor(), 'doc_id': doc_id, 'question': question, 'passages': indices})
        return jsonify(conditions=conditions, draft_token=token)

    @app.post('/api/sessions/<sid>/verify-document')
    def document_review_verify(sid):
        return jsonify(document_reviews.verify(visitor(), sid, body())), 201

    @app.delete('/api/documents/<doc_id>')
    def document_delete(doc_id):
        documents.delete(visitor(), doc_id)
        return jsonify(status='ok')

    @app.post('/api/ai/sample')
    def sample_ai_answer():
        data = body()
        if data.get('consent') is not True:
            raise ValueError('请先同意将问题与示例政策发送给 AI 服务')
        question = document_reviews.text(data.get('question'), '请输入核查问题', 300)
        kind = data.get('kind')
        if kind not in ('graduation', 'exchange'):
            raise ValueError('请选择毕业或交换示例')
        sources = [p for p in backend.POLICIES if p['kind'] == kind]
        document = {'id': 'sample:' + kind, 'name': kind, 'passages': [
            {'kind': 'paragraph', 'number': i + 1,
             'text': p['title'] + '（教学示例）\n适用范围：' + p['scope'] + '\n' + p['text']}
            for i, p in enumerate(sources)]}
        return jsonify(ai_service.answer_question(visitor(), question, document, data.get('language')))

    @app.post('/api/evaluate')
    def evaluate():
        data = body()
        record = backend.evaluate(data)
        if data.get('answer_id'):
            record['ai_answer'] = ai_service.get_answer(visitor(), data['answer_id'], 'sample:' + record['kind'], record['question'])
        return jsonify(backend.persist(record, owner=visitor())), 201

    @app.post('/api/sessions/<sid>/open-source')
    def open_source(sid):
        return jsonify(backend.update_session(sid, visitor(), source=body().get('source_id')))

    @app.post('/api/sessions/<sid>/save')
    def save(sid):
        body()
        return jsonify(backend.update_session(sid, visitor(), save=True))

    static_files = {'': 'index.html', 'app.js': 'app.js', 'style.css': 'style.css',
                    'i18n.js': 'i18n.js', 'translations.json': 'translations.json'}

    @app.get('/')
    @app.get('/<path:name>')
    def static(name=''):
        if name not in static_files:
            return error('页面不存在', 404)
        return send_file(backend.ROOT / 'static' / static_files[name])

    @app.errorhandler(LookupError)
    def missing_record(exc):
        return error('未找到核查记录', 404)

    @app.errorhandler(ValueError)
    @app.errorhandler(TypeError)
    def bad_input(exc):
        return error(str(exc), 400)

    @app.errorhandler(backend.sqlite3.Error)
    def unavailable(exc):
        app.logger.error('Database operation failed: %s', type(exc).__name__)
        return error('暂时无法访问数据库，请稍后重试', 503)

    @app.errorhandler(HTTPException)
    def http_error(exc):
        messages = {400: '请求内容无效', 404: '页面不存在', 405: '请求方法不支持', 413: '请求大小无效'}
        return error(messages.get(exc.code, '请求未完成'), exc.code)

    @app.errorhandler(Exception)
    def unexpected(exc):
        app.logger.error('Unexpected request failure: %s', type(exc).__name__)
        return error('服务暂时不可用，请稍后重试', 500)

    return app


def main():
    from local_config import load_local_env
    load_local_env()
    backend.DB_PATH = Path(os.environ.get('POLICY_ASSIST_DB', backend.ROOT / 'data' / 'policy.db'))
    parser = argparse.ArgumentParser()
    parser.add_argument('--host', default=os.environ.get('HOST', '0.0.0.0' if os.environ.get('PORT') else '127.0.0.1'))
    parser.add_argument('--port', type=int, default=int(os.environ.get('PORT', '8765')))
    args = parser.parse_args()
    from waitress import serve
    app = create_app()
    print(f'Policy-Assist running at http://{args.host}:{args.port}', flush=True)
    serve(app, host=args.host, port=args.port, threads=4, max_request_body_size=documents.MAX_UPLOAD + 65536,
          max_request_header_size=16384, channel_timeout=30, clear_untrusted_proxy_headers=True)


if __name__ == '__main__':
    main()
