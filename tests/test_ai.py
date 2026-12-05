"""No paid API calls: exercise transport and review integrity with mocked responses."""
import json
import os
from pathlib import Path
import tempfile
import time
from itsdangerous import URLSafeTimedSerializer
import unittest
from unittest.mock import patch, MagicMock

import backend
import documents
import ai_service
from server import create_app

CONFIG = {'AI_ENABLED':'1','AI_BASE_URL':'https://model.example/v1','AI_API_KEY':'test-only',
          'AI_MODEL':'test-model','AI_USER_DAILY_LIMIT':'10','AI_GLOBAL_DAILY_LIMIT':'100'}


class AITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = patch.object(backend, 'DB_PATH', Path(self.temp.name)/'test.db')
        self.db.start(); self.addCleanup(self.db.stop)
        self.env = patch.dict(os.environ, CONFIG)
        self.env.start(); self.addCleanup(self.env.stop)
        self.app = create_app({'TESTING':True, 'SECRET_KEY':'test-ai-'*8})
        self.client = self.app.test_client()
        bootstrap = self.client.get('/api/bootstrap').json
        self.headers = {'X-CSRF-Token':bootstrap['token']}
        with self.client.session_transaction() as s:
            self.owner = s['visitor']
        self.doc = documents.save(self.owner, 'guide.txt', [
            {'kind':'paragraph','number':1,'text':'Applicants need 30 credits and a supervisor.'},
            {'kind':'paragraph','number':2,'text':'Deadline March 15.'}])
        self.path = '/api/documents/'+self.doc['id']
        self.body = {'question':'Application requirements?', 'passages':[0], 'consent':True}
        self.output = {'conditions':[{'label':'At least 30 credits','source_indices':[0]},
                                    {'label':'A supervisor','source_indices':[0]}]}

    def draft(self, body=None):
        return self.client.post(self.path+'/ai-draft',json=body or self.body,headers=self.headers)

    def test_disabled_consent_csrf_and_isolation(self):
        with patch('ai_service.call_model') as call:
            with patch.dict(os.environ, {'AI_ENABLED':'0'}):
                self.assertFalse(self.client.get('/api/bootstrap').json['ai']['enabled'])
                self.assertEqual(self.draft().status_code,400)
            self.assertEqual(self.draft({**self.body,'consent':False}).status_code,400)
            self.assertEqual(self.client.post(self.path+'/ai-draft',json=self.body).status_code,403)
            other=self.app.test_client()
            h={'X-CSRF-Token':other.get('/api/bootstrap').json['token']}
            self.assertEqual(other.post(self.path+'/ai-draft',json=self.body,headers=h).status_code,404)
            self.assertEqual(self.draft({**self.body,'passages':[99]}).status_code,400)
            call.assert_not_called()
        self.assertNotIn('test-only',json.dumps(self.client.get('/api/bootstrap').json))

    def test_draft_edit_confirm_snapshot_and_export(self):
        with patch('ai_service.call_model',return_value=self.output):
            draft=self.draft().json
        payload={'question':self.body['question'],'passages':[0], 'background':'32 credits',
                 'conditions':draft['conditions'],'draft_token':draft['draft_token'],'ai_confirmed':True}
        payload['conditions'][0]['label']='Edited: approved credits >= 30'
        result=self.client.post(self.path+'/review',json=payload,headers=self.headers)
        self.assertEqual(result.status_code,201)
        record=result.json
        self.assertTrue(record['ai_assisted'])
        self.assertEqual(len(record['checks']),2)
        self.assertEqual(record['checks'][0]['label'],payload['conditions'][0]['label'])
        self.assertEqual(record['checks'][0]['requirement'],self.doc['passages'][0]['text'])
        self.assertTrue(all(c['status']=='missing' for c in record['checks']))
        path='/api/sessions/'+record['id']
        checks=[{'id':c['id'],'value':'confirmed','reason':'Compared original','status':'met'} for c in record['checks']]
        verification={'background':'32 credits','scope_confirmed':True,'checks':checks}
        self.assertEqual(self.client.post(path+'/verify-document',json=verification,headers=self.headers).status_code,400)
        self.client.post(path+'/open-source',json={'source_id':'article-0'},headers=self.headers)
        verified=self.client.post(path+'/verify-document',json=verification,headers=self.headers)
        self.assertEqual(verified.status_code,201)
        self.client.delete(self.path,headers=self.headers)
        exported=self.client.get('/api/sessions/'+verified.json['id']+'/export?lang=en').get_data(as_text=True)
        self.assertIn('AI-assisted',exported)
        self.assertIn(self.doc['passages'][0]['text'],exported)

    def test_invalid_model_outputs_and_errors_are_safe(self):
        outputs=[{}, {'conditions':[]}, {'conditions':[{'label':'invented','source_indices':[1]}]},
                 {'conditions':[{'label':'bool reference','source_indices':[True]}]},
                 {'conditions':[{'label':'x'*301,'source_indices':[0]}]}]
        for output in outputs:
            with patch('ai_service.call_model',return_value=output):
                self.assertEqual(self.draft().status_code,400)
        with patch('ai_service.call_model',side_effect=TimeoutError('test-only private text')):
            response=self.draft()
            self.assertEqual(response.status_code,400)
            self.assertNotIn('private text',response.get_data(as_text=True))
            self.assertNotIn('test-only',response.get_data(as_text=True))
        # A failed AI call does not block the ordinary review flow.
        response=self.client.post(self.path+'/review',json={'question':'deadline','background':'checking','passages':[0]},headers=self.headers)
        self.assertEqual(response.status_code,201)

    def test_signed_draft_cannot_be_reused_for_other_inputs(self):
        with patch('ai_service.call_model',return_value=self.output):
            draft=self.draft().json
        payload={'question':self.body['question'],'passages':[0], 'background':'32 credits',
                 'conditions':draft['conditions'],'draft_token':draft['draft_token'],'ai_confirmed':True}
        for change in [{'ai_confirmed':False}, {'draft_token':None}, {'draft_token':'forged'}, {'question':'Another question'}, {'passages':[1]},
                       {'conditions':[{'label':'bad citation','source_indices':[1]}]}]:
            self.assertEqual(self.client.post(self.path+'/review',json={**payload,**change},headers=self.headers).status_code,400)

    def test_expired_draft_is_rejected(self):
        with patch('itsdangerous.timed.TimestampSigner.get_timestamp', return_value=int(time.time())-3602):
            token=URLSafeTimedSerializer(self.app.secret_key,salt='ai-draft').dumps(
                {'owner':self.owner,'doc_id':self.doc['id'],'question':self.body['question'],'passages':[0]})
        payload={'question':self.body['question'],'passages':[0],'background':'checking',
                 'conditions':self.output['conditions'],'draft_token':token,'ai_confirmed':True}
        self.assertEqual(self.client.post(self.path+'/review',json=payload,headers=self.headers).status_code,400)

    def test_daily_quota_survives_app_instances_and_limits_failures(self):
        with patch.dict(os.environ, {'AI_GLOBAL_DAILY_LIMIT':'1'}), patch('ai_service.call_model',side_effect=TimeoutError()) as call:
            self.assertEqual(self.draft().status_code,400)
            self.assertIn('次数',self.draft().json['error'])
            self.assertEqual(call.call_count,1)

    def test_transport_sends_only_selected_text_and_rejects_truncation(self):
        response=MagicMock()
        response.__enter__.return_value=response
        output={'choices':[{'finish_reason':'stop','message':{'content':json.dumps(self.output)}}]}
        response.read.return_value=json.dumps(output).encode()
        opener=MagicMock(); opener.open.return_value=response
        with patch('ai_service.request.build_opener',return_value=opener):
            self.assertEqual(self.draft().status_code,200)
        req=opener.open.call_args.args[0]
        data=json.loads(req.data)
        sent=json.loads(data['messages'][1]['content'])
        self.assertEqual(sent['passages'],[{'index':0,'text':self.doc['passages'][0]['text']}])
        self.assertNotIn('background',sent)
        self.assertEqual(req.full_url,'https://model.example/v1/chat/completions')
        self.assertEqual(opener.open.call_args.kwargs['timeout'],20)
        output['choices'][0]['finish_reason']='length'
        response.read.return_value=json.dumps(output).encode()
        with patch('ai_service.request.build_opener',return_value=opener):
            self.assertEqual(self.draft().status_code,400)

    def test_public_config_rejects_unsafe_endpoints(self):
        for base in ['http://model.example', 'https://user:pass@example.com', 'https://example.com?key=x']:
            with patch.dict(os.environ, {'AI_BASE_URL':base}):
                self.assertFalse(ai_service.public_config()['enabled'])


if __name__=='__main__':
    unittest.main()
