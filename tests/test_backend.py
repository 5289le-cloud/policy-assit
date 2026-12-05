"""Business rules and Flask API integration; browser_smoke exercises Waitress."""
import copy
import json
from pathlib import Path
import tempfile
import sqlite3
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import unittest
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import backend
from server import create_app


PROFILE = dict(degree='硕士', programme='计算机科学', intake=2024,
               credits=30, required_course='yes', project='yes',
               gpa=3.4, overall=7, listening=7, reading=7, speaking=6.5, writing=6.5)


def data(question='毕业学分要求', **changes):
    profile = {**PROFILE, **changes}
    return dict(question=question, profile=profile)


class RuleTests(unittest.TestCase):
    def test_graduation_all_conditions(self):
        s = backend.evaluate(data())
        self.assertEqual(s['kind'], 'graduation')
        self.assertTrue(all(c['status'] == 'met' for c in s['checks']))
        self.assertIn('学院确认', s['conclusion'])

    def test_credits_alone_not_sufficient(self):
        s = backend.evaluate(data(project='no'))
        self.assertEqual(s['checks'][-1]['status'], 'unmet')
        self.assertIn('未达到', s['conclusion'])

    def test_unknown_requires_explicit_acknowledgement(self):
        d = data(project='unknown')
        for ack in [None, False, 'true', 1]:
            d['acknowledge_missing'] = ack
            with self.assertRaises(ValueError):
                backend.evaluate(d)
        d['acknowledge_missing'] = True
        self.assertEqual(backend.evaluate(d)['checks'][-1]['status'], 'missing')

    def test_exchange_missing_writing_never_passes(self):
        d = data('海外交换资格', writing=None)
        with self.assertRaisesRegex(ValueError, '未提供'):
            backend.evaluate(d)
        d['acknowledge_missing'] = True
        s = backend.evaluate(d)
        writing = next(c for c in s['checks'] if c['label'] == '雅思写作')
        self.assertEqual(writing['status'], 'missing')
        self.assertIn('不能确认', s['conclusion'])

    def test_exchange_uses_host_threshold_and_preserves_conflict(self):
        s = backend.evaluate(data('exchange eligibility', writing=6.0))
        writing = next(c for c in s['checks'] if c['label'] == '雅思写作')
        self.assertEqual(writing['status'], 'unmet')
        self.assertEqual(writing['sources'], ['exchange-host'])
        self.assertEqual(s['checks'][-2]['status'], 'unresolved')
        self.assertEqual(s['checks'][-1]['status'], 'unresolved')

    def test_language_exemption_needs_confirmation(self):
        s = backend.evaluate(data('海外交换', language_exempt=True, writing=None))
        self.assertFalse(any(c['status'] == 'missing' for c in s['checks']))
        self.assertEqual(next(c for c in s['checks'] if c['label'] == '语言豁免资格')['status'], 'unresolved')

    def test_out_of_scope_does_not_claim_failure(self):
        for values in [dict(degree='本科'), dict(programme='其他专业'), dict(intake=2020), dict(degree='其他')]:
            s = backend.evaluate(data(credits=5, project='no', **values))
            self.assertTrue(all(c['status'] == 'unresolved' for c in s['checks']))
            self.assertIn('无法判断', s['conclusion'])

    def test_numeric_validation(self):
        for key, bad in [('credits', -1), ('gpa', 5), ('overall', 10), ('writing', float('nan')), ('credits', float('inf')), ('credits', True), ('intake', True), ('gpa', '3.4')]:
            with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                backend.evaluate(data(**{key: bad}))

    def test_question_scope_and_type(self):
        for q in ['', 'x', '奖学金申请', '毕业学分和交换资格', 123, None]:
            with self.subTest(q=q), self.assertRaises(ValueError):
                backend.evaluate(data(q))

    def test_all_conditions_have_valid_sources(self):
        for q in ['毕业学分', '海外交换']:
            s = backend.evaluate(data(q))
            ids = {src['id'] for src in s['sources']}
            self.assertTrue(all(c['sources'] and set(c['sources']) <= ids for c in s['checks']))

    def test_evaluation_does_not_mutate_input(self):
        original = data()
        copied = copy.deepcopy(original)
        backend.evaluate(original)
        self.assertEqual(original, copied)


class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_db = backend.DB_PATH
        backend.DB_PATH = Path(self.tmp.name) / 'test.db'
        self.app = create_app({'TESTING': True, 'SECRET_KEY': 'test-secret-' * 5, 'TRUSTED_HOSTS': ['localhost']})
        self.client = self.app.test_client()
        self.token = self.client.get('/api/bootstrap').json['token']
        with self.client.session_transaction() as session:
            self.owner = session['visitor']

    def tearDown(self):
        backend.DB_PATH = self.old_db
        self.tmp.cleanup()

    def request(self, path, body=None, token=True, raw=None):
        headers = {'X-CSRF-Token': self.token} if token else {}
        content = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        response = self.client.open(path, method='POST' if content is not None else 'GET', data=content,
                                    headers=headers, content_type='application/json')
        with response:
            return response.status_code, response.json if response.is_json else response.get_data(as_text=True)

    def test_static_and_bootstrap(self):
        for path in ['/', '/app.js', '/style.css', '/api/health']:
            self.assertEqual(self.request(path)[0], 200)
        code, result = self.request('/api/bootstrap')
        self.assertEqual(code, 200)
        self.assertEqual(result['token'], self.token)
        self.assertEqual(len(result['policies']), 4)

    def test_save_reopen_export_and_edit_preserves_snapshot(self):
        code, s = self.request('/api/evaluate', data('交换资格'))
        self.assertEqual(code, 201)
        base = '/api/sessions/' + s['id']
        self.assertEqual(self.request(base + '/open-source', {'source_id':'exchange-general'})[0], 200)
        self.assertEqual(self.request(base + '/save', {})[0], 200)
        saved = self.request('/api/reviews')[1]
        self.assertIn(s['id'], [r['id'] for r in saved])
        reopened = self.request(base)[1]
        self.assertEqual(reopened['opened_sources'], ['exchange-general'])
        code, exported = self.request(base + '/export')
        self.assertEqual(code, 200)
        for text in ['2024 级', '交换', '仍需跟进', '版本 2025.2', '校级指南', '待确认', '已打开']:
            self.assertIn(text, exported)
        _, revised = self.request('/api/evaluate', data('交换资格', writing=6.0))
        self.assertNotEqual(revised['id'], s['id'])
        self.assertEqual(self.request(base)[1]['profile']['writing'], 6.5)
        # New SQLite connection reads a persisted record, not an in-memory session.
        self.assertEqual(backend.get_session(s['id'], owner=self.owner)['opened_sources'], ['exchange-general'])

    def test_csrf_required_and_invalid_requests_rejected(self):
        self.assertEqual(self.request('/api/evaluate', data(), token=False)[0], 403)
        self.assertEqual(self.request('/api/evaluate', raw=b'{')[0], 400)
        self.assertEqual(self.request('/api/evaluate', raw=b'[]')[0], 400)
        self.assertEqual(self.request('/api/evaluate', data(writing=-1))[0], 400)
        self.assertEqual(self.request('/api/evaluate', raw=b'x'*32769)[0], 413)

    def test_unrelated_sources_and_missing_sessions(self):
        _, s = self.request('/api/evaluate', data())
        base = '/api/sessions/' + s['id']
        self.assertEqual(self.request(base + '/open-source', {'source_id':'exchange-host'})[0], 400)
        self.assertEqual(self.request('/api/sessions/'+'0'*24)[0], 404)
        self.assertEqual(self.request('/../backend.py')[0], 404)

    def test_open_source_is_idempotent_and_save_flag_survives(self):
        _, s = self.request('/api/evaluate', data())
        base = '/api/sessions/' + s['id']
        self.request(base + '/save', {})
        for _ in range(3):
            code, updated = self.request(base + '/open-source', {'source_id':'grad-general'})
        self.assertEqual(code, 200)
        self.assertEqual(updated['opened_sources'], ['grad-general'])
        self.assertIn(s['id'], [r['id'] for r in self.request('/api/reviews')[1]])

    def test_english_export_preserves_original_question_and_source(self):
        question = '交换资格：请保留我写的中文问题'
        _, session = self.request('/api/evaluate', data(question))
        base = '/api/sessions/' + session['id']
        code, english = self.request(base + '/export?lang=en')
        self.assertEqual(code, 200)
        for text in ['Policy-Assist Review Summary', 'Unresolved', 'At least 6.5', 'English reference translation', 'Original passage (Chinese)', question, session['sources'][0]['text']]:
            self.assertIn(text, english)
        self.assertNotIn('待确认', english)
        self.assertIn('核查摘要', self.request(base + '/export?lang=zh-CN')[1])
        self.assertIn('核查摘要', self.request(base + '/export?lang=unsupported')[1])
        self.assertEqual(self.request(base)[1], session)

    def test_language_resources(self):
        self.assertEqual(self.request('/i18n.js')[0], 200)
        code, catalog = self.request('/translations.json')
        self.assertEqual(code, 200)
        self.assertEqual(catalog['messages']['未提供'], 'Not provided')


class IsolationTests(unittest.TestCase):
    setUp = HTTPTests.setUp
    tearDown = HTTPTests.tearDown
    request = HTTPTests.request
    def test_other_visitor_cannot_list_read_export_save_or_open(self):
        _, record = self.request('/api/evaluate', data())
        base = '/api/sessions/' + record['id']
        self.request(base + '/save', {})
        other = self.app.test_client()
        token = other.get('/api/bootstrap').json['token']
        self.assertNotEqual(token, self.token)
        self.assertEqual(other.get('/api/reviews').json, [])
        for suffix in ['', '/export', '/export?lang=en']:
            self.assertEqual(other.get(base + suffix).status_code, 404)
        for suffix, payload in [('/save', {}), ('/open-source', {'source_id': 'grad-general'})]:
            response = other.post(base + suffix, json=payload, headers={'X-CSRF-Token': token})
            self.assertEqual(response.status_code, 404)
        self.assertEqual(other.post('/api/evaluate', json=data(), headers={'X-CSRF-Token': self.token}).status_code, 403)
        self.assertEqual(self.request(base)[1]['opened_sources'], [])

    def test_missing_and_forged_cookie_rejected(self):
        anonymous = self.app.test_client()
        self.assertEqual(anonymous.get('/api/reviews').status_code, 401)
        self.assertEqual(anonymous.post('/api/evaluate', json=data(), headers={'X-CSRF-Token': self.token}).status_code, 403)
        cookie = self.client.get_cookie('policy_visitor').value
        signed, signature = cookie.rsplit('.', 1)
        forged = ('A' if signature[0] != 'A' else 'B') + signature[1:]
        anonymous.set_cookie('policy_visitor', signed + '.' + forged)
        self.assertEqual(anonymous.get('/api/reviews').status_code, 401)

    def test_identity_and_records_survive_app_restart(self):
        _, record = self.request('/api/evaluate', data())
        self.request('/api/sessions/' + record['id'] + '/save', {})
        new_app = create_app({'TESTING': True, 'SECRET_KEY': self.app.secret_key, 'TRUSTED_HOSTS': ['localhost']})
        browser = new_app.test_client()
        browser.set_cookie('policy_visitor', self.client.get_cookie('policy_visitor').value)
        self.assertEqual(browser.get('/api/bootstrap').json['token'], self.token)
        self.assertEqual(browser.get('/api/reviews').json[0]['id'], record['id'])

    def test_secure_cookie_in_production_and_invalid_host(self):
        with patch.dict('os.environ', {'APP_ENV': 'production', 'ALLOWED_HOSTS': 'example.test'}):
            app = create_app({'TESTING': True, 'SECRET_KEY': 'production-test-' * 4})
            response = app.test_client().get('/api/bootstrap', base_url='https://example.test')
            cookie = response.headers['Set-Cookie']
            for value in ['__Host-policy_visitor=', 'Secure', 'HttpOnly', 'SameSite=Lax', 'Path=/']:
                self.assertIn(value, cookie)
            self.assertIn('max-age=', response.headers['Strict-Transport-Security'])
            self.assertEqual(app.test_client().get('/api/health', base_url='https://other.test').status_code, 400)

    def test_concurrent_source_views_and_save_preserved(self):
        _, record = self.request('/api/evaluate', data())
        calls = [('grad-general', False), ('grad-programme', False), (None, True)] * 3
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(lambda item: backend.update_session(record['id'], self.owner, source=item[0], save=item[1]), calls))
        restored = backend.get_session(record['id'], owner=self.owner)
        self.assertEqual(set(restored['opened_sources']), {'grad-general', 'grad-programme'})
        self.assertEqual(len(backend.list_reviews(self.owner)), 1)

    def test_malformed_json_and_security_headers(self):
        for raw in [b'{"score":NaN}', b'{"score":Infinity}', b'\xff']:
            self.assertEqual(self.request('/api/evaluate', raw=raw)[0], 400)
        response = self.client.get('/')
        self.assertIn("frame-ancestors 'none'", response.headers['Content-Security-Policy'])
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        response.close()
        self.assertEqual(self.client.get('/api/health', base_url='http://untrusted.test').status_code, 400)


class MigrationTests(unittest.TestCase):
    def test_old_rows_preserved_without_being_exposed(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_path = backend.DB_PATH
            backend.DB_PATH = Path(tmp) / 'legacy.db'
            record = backend.evaluate(data())
            try:
                with closing(sqlite3.connect(backend.DB_PATH)) as db, db:
                    db.execute('CREATE TABLE sessions (id TEXT PRIMARY KEY, payload TEXT NOT NULL, saved INTEGER DEFAULT 0, updated TEXT NOT NULL)')
                    db.execute('INSERT INTO sessions VALUES (?,?,?,?)', (record['id'], json.dumps(record), 1, backend.now()))
                app = create_app({'TESTING': True, 'SECRET_KEY': 'migration-test-' * 4})
                browser = app.test_client()
                browser.get('/api/bootstrap')
                self.assertEqual(browser.get('/api/reviews').json, [])
                self.assertEqual(browser.get('/api/sessions/' + record['id']).status_code, 404)
                self.assertEqual(backend.get_session(record['id'], owner='legacy-local'), record)
            finally:
                backend.DB_PATH = old_path


if __name__ == '__main__':
    unittest.main(verbosity=2)
