import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import backend
import documents
from server import create_app


class DocumentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path_patch = patch.object(backend, 'DB_PATH', Path(self.tmp.name) / 'db.sqlite')
        self.path_patch.start()
        self.app = create_app({'TESTING': True, 'SECRET_KEY': 'test-documents-' * 4})
        self.client = self.app.test_client()
        self.token = self.client.get('/api/bootstrap').json['token']
        self.headers = {'X-CSRF-Token': self.token}

    def tearDown(self):
        self.path_patch.stop()
        self.tmp.cleanup()

    def upload(self, text=b'Application deadline: March 15.', name='article.txt'):
        response = self.client.post('/api/documents', data={'file': (io.BytesIO(text), name)}, headers=self.headers)
        response.request.close()
        response.request.environ['wsgi.input'].close()
        return response

    def test_upload_search_isolation_delete(self):
        response = self.upload()
        self.assertEqual(response.status_code, 201)
        doc_id = response.json['id']
        path = '/api/documents/' + doc_id
        result = self.client.post(path + '/search', json={'question': 'deadline'}, headers=self.headers)
        self.assertEqual(result.json['matches'][0]['text'], 'Application deadline: March 15.')
        self.assertEqual(result.json['matches'][0]['number'], 1)
        self.assertEqual(self.client.post(path + '/search', json={'question': 'volcano'}, headers=self.headers).json['matches'], [])
        other = self.app.test_client()
        other_headers = {'X-CSRF-Token': other.get('/api/bootstrap').json['token']}
        self.assertEqual(other.get('/api/documents').json, [])
        self.assertEqual(other.get(path).status_code, 404)
        self.assertEqual(other.post(path + '/search', json={'question': 'deadline'}, headers=other_headers).status_code, 404)
        self.assertEqual(other.delete(path, headers=other_headers).status_code, 404)
        self.assertEqual(self.client.delete(path, headers=self.headers).status_code, 200)
        self.assertEqual(self.client.get(path).status_code, 404)

    def test_csrf_and_validation(self):
        self.assertEqual(self.client.post('/api/documents').status_code, 403)
        self.assertEqual(self.upload(name='x.exe').status_code, 400)
        self.assertEqual(self.upload(b'', 'empty.txt').status_code, 400)
        self.assertEqual(self.upload(b'bad', 'bad.pdf').status_code, 400)
        self.assertEqual(self.upload(b'x' * (documents.MAX_UPLOAD + 1)).status_code, 400)

    def test_upload_larger_than_json_limit_and_quota(self):
        self.assertEqual(self.upload(b'hello world\n' * 4000).status_code, 201)
        for _ in range(9):
            self.assertEqual(self.upload().status_code, 201)
        self.assertEqual(self.upload().status_code, 400)

    def test_docx_and_chinese(self):
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, 'w') as z:
            z.writestr('word/document.xml', '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>申请条件：完成30学分。</w:t></w:r></w:p></w:body></w:document>')
        passages = documents.extract('test.docx', raw.getvalue())
        self.assertEqual(passages[0]['text'], '申请条件：完成30学分。')
        self.assertEqual(passages[0]['number'], 1)
        self.assertTrue(documents.search({'name': 'test', 'passages': passages}, '申请条件有哪些')['matches'])
        with self.assertRaises(ValueError):
            documents.extract('bad.docx', b'not a zip')

    def test_article_review_workflow(self):
        doc_id = self.upload(b'Applicants need 30 credits.').json['id']
        response = self.client.post('/api/documents/' + doc_id + '/review',
            json={'question': 'How many credits?', 'background': 'I have 32 credits.', 'passages': [0]}, headers=self.headers)
        self.assertEqual(response.status_code, 201)
        record = response.json
        sid = record['id']
        self.assertEqual(record['checks'][0]['status'], 'missing')
        check_id = record['checks'][0]['id']
        data = {'background': 'I have 32 credits.', 'scope_confirmed': True,
                'checks': [{'id': check_id, 'value': '32 credits', 'reason': '32 is above 30', 'status': 'met'}]}
        path = '/api/sessions/' + sid
        self.assertEqual(self.client.post(path + '/verify-document', json=data, headers=self.headers).status_code, 400)
        self.assertEqual(self.client.post(path + '/open-source', json={'source_id': check_id}, headers=self.headers).status_code, 200)
        data['scope_confirmed'] = False
        self.assertEqual(self.client.post(path + '/verify-document', json=data, headers=self.headers).status_code, 400)
        data['scope_confirmed'] = True
        reviewed = self.client.post(path + '/verify-document', json=data, headers=self.headers)
        self.assertEqual(reviewed.status_code, 201)
        self.assertEqual(reviewed.json['checks'][0]['status'], 'met')
        self.assertNotEqual(reviewed.json['id'], sid)
        self.assertEqual(self.client.get(path).json['checks'][0]['status'], 'missing')
        saved_path = '/api/sessions/' + reviewed.json['id']
        self.assertEqual(self.client.post(saved_path + '/save', json={}, headers=self.headers).status_code, 200)
        self.assertEqual(self.client.get('/api/reviews').json[0]['kind'], 'document')
        self.client.delete('/api/documents/' + doc_id, headers=self.headers)
        exported = self.client.get(saved_path + '/export?lang=en').get_data(as_text=True)
        self.assertIn('Applicants need 30 credits.', exported)
        self.assertIn('32 is above 30', exported)
        self.assertIn('Guided self-assessment', exported)
        other = self.app.test_client()
        headers = {'X-CSRF-Token': other.get('/api/bootstrap').json['token']}
        self.assertEqual(other.post(saved_path + '/verify-document', json=data, headers=headers).status_code, 404)
        self.assertEqual(other.get(saved_path + '/export').status_code, 404)

    def test_article_missing_details_never_pass(self):
        doc_id = self.upload().json['id']
        path = '/api/documents/' + doc_id + '/review'
        request = {'question': 'Deadline?', 'background': 'Still checking', 'passages': [99]}
        self.assertEqual(self.client.post(path, json=request, headers=self.headers).status_code, 400)
        request['passages'] = [0]
        record = self.client.post(path, json=request, headers=self.headers).json
        data = {'background': 'Still checking', 'scope_confirmed': False,
                'checks': [{'id': record['checks'][0]['id'], 'value': '', 'reason': '', 'status': 'unresolved'}]}
        reviewed = self.client.post('/api/sessions/' + record['id'] + '/verify-document', json=data, headers=self.headers)
        self.assertEqual(reviewed.json['checks'][0]['status'], 'missing')
        self.assertFalse(reviewed.json['scope_confirmed'])

    def test_embedded_wsgi_executable(self):
        with patch.object(documents.sys, 'executable', '/not-python/uwsgi'):
            passages = documents.extract_isolated('article.txt', b'Application deadline: March 15.')
        self.assertEqual(passages[0]['text'], 'Application deadline: March 15.')

    def test_pdf_page_citation_and_scanned_rejection(self):
        from pypdf import PdfWriter
        from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
        writer = PdfWriter()
        page = writer.add_blank_page(width=300, height=300)
        font = DictionaryObject({NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/Type1'), NameObject('/BaseFont'): NameObject('/Helvetica')})
        page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({NameObject('/F1'): writer._add_object(font)})})
        stream = DecodedStreamObject()
        stream.set_data(b'BT /F1 12 Tf 10 200 Td (Deadline March 15) Tj ET')
        page[NameObject('/Contents')] = writer._add_object(stream)
        raw = io.BytesIO()
        writer.write(raw)
        passages = documents.extract('article.pdf', raw.getvalue())
        self.assertEqual(passages[0]['kind'], 'page')
        self.assertEqual(passages[0]['number'], 1)
        self.assertIn('Deadline March 15', passages[0]['text'])
        blank = PdfWriter()
        blank.add_blank_page(width=300, height=300)
        raw = io.BytesIO()
        blank.write(raw)
        with self.assertRaisesRegex(ValueError, 'OCR'):
            documents.extract('scan.pdf', raw.getvalue())


if __name__ == '__main__':
    unittest.main()
