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
        with patch.dict(os.environ, {'AI_ENABLE_THINKING':'0'}), patch('ai_service.request.build_opener',return_value=opener):
            self.assertEqual(self.draft().status_code,200)
        req=opener.open.call_args.args[0]
        data=json.loads(req.data)
        self.assertIs(data['enable_thinking'],False)
        sent=json.loads(data['messages'][1]['content'])
        self.assertEqual(sent['passages'],[{'index':0,'text':self.doc['passages'][0]['text']}])
        self.assertNotIn('background',sent)
        self.assertEqual(req.full_url,'https://model.example/v1/chat/completions')
        self.assertEqual(opener.open.call_args.kwargs['timeout'],20)
        output['choices'][0]['finish_reason']='length'
        response.read.return_value=json.dumps(output).encode()
        with patch('ai_service.request.build_opener',return_value=opener):
            self.assertEqual(self.draft().status_code,400)

    def test_background_extracts_only_quoted_facts(self):
        question = 'I have 32 approved credits. Can I graduate?'
        output = {**self.answer_output(), 'user_facts':['32 approved credits'],
                  'profile_fields':[{'field':'credits','value':32,'quote':'32 approved credits'}]}
        with patch('ai_service.request_json', return_value=output):
            result = self.answer(question=question)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json['extracted_profile'], {'credits':32})
        self.assertEqual(result.json['user_facts'], ['32 approved credits'])
        for bad in [dict(output, user_facts=['A supervisor']),
                    dict(output, profile_fields=[{'field':'credits','value':999,'quote':'32 approved credits'}]),
                    dict(output, profile_fields=[{'field':'degree','value':'硕士','quote':'I am a master'}])]:
            with patch('ai_service.request_json', return_value=bad):
                answer = self.answer(question=question)
                self.assertEqual(answer.status_code, 200)
                self.assertTrue(answer.json['background_needs_review'])
                self.assertEqual(answer.json['claims'], output['claims'])

    def test_background_paraphrase_with_evidence_and_partial_failure(self):
        question = '我的绩点是三点四，想申请交换。'
        output = {**self.answer_output(), 'user_facts':[
            {'text':'GPA 为 3.4', 'quote':'我的绩点是三点四'},
            {'text':'雅思 7 分', 'quote':'雅思 7 分'}],
            'profile_fields':[{'field':'gpa','value':3.4,'quote':'我的绩点是三点四'}, None]}
        with patch('ai_service.request_json',return_value=output):
            answer = self.answer(question=question)
        self.assertEqual(answer.status_code,200)
        self.assertEqual(answer.json['user_facts'],['GPA 为 3.4'])
        self.assertEqual(answer.json['extracted_profile'],{'gpa':3.4})
        self.assertTrue(answer.json['background_needs_review'])
        self.assertEqual(answer.json['user_fact_evidence']['GPA 为 3.4'],'我的绩点是三点四')

    def test_sample_ai_consent_context_and_snapshot(self):
        question = 'Can I graduate with 32 approved credits?'
        payload = {'question':question, 'kind':'graduation', 'consent':True}
        with patch('ai_service.request_json', return_value=self.answer_output()) as model:
            self.assertEqual(self.client.post('/api/ai/sample', json={**payload,'consent':False}, headers=self.headers).status_code,400)
            model.assert_not_called()
            answer = self.client.post('/api/ai/sample', json=payload, headers=self.headers)
            self.assertEqual(answer.status_code,200)
            self.assertIn('教学示例', model.call_args.args[1]['passages'][0]['text'])
        profile = {'degree':'硕士','programme':'计算机科学','intake':2024,'credits':32,
                   'required_course':'yes','project':'yes'}
        data = {'question':question,'profile':profile,'answer_id':answer.json['id']}
        saved = self.client.post('/api/evaluate',json=data,headers=self.headers)
        self.assertEqual(saved.status_code,201)
        self.assertEqual(saved.json['ai_answer']['id'],answer.json['id'])
        exported = self.client.get('/api/sessions/'+saved.json['id']+'/export').get_data(as_text=True)
        self.assertIn('Assisted answer', exported)
        self.assertEqual(self.client.post('/api/evaluate',json={**data,'question':'Can I graduate?'},headers=self.headers).status_code,400)
        other=self.app.test_client(); h={'X-CSRF-Token':other.get('/api/bootstrap').json['token']}
        self.assertEqual(other.post('/api/evaluate',json=data,headers=h).status_code,400)

    def test_automatic_evidence_uses_saved_ai_citations(self):
        with patch('ai_service.request_json', return_value=self.answer_output()):
            answer = self.answer().json
        payload = {'question':'What is required?', 'background':'Checking',
                   'answer_id':answer['id'], 'automatic_evidence':True, 'passages':[1]}
        review = self.client.post(self.path+'/review',json=payload,headers=self.headers)
        self.assertEqual(review.status_code,201)
        self.assertEqual([s['id'] for s in review.json['sources']], ['article-0'])
        self.assertTrue(review.json['automatic_evidence'])
        with patch('ai_service.request_json', return_value={**self.answer_output(), 'status':'insufficient',
                    'claims':[], 'missing_information':['No evidence']}):
            empty = self.answer().json
        rejected = self.client.post(self.path+'/review',json={**payload,'answer_id':empty['id']},headers=self.headers)
        self.assertEqual(rejected.status_code,400)
        self.assertEqual(self.client.post(self.path+'/review',json={**payload,'answer_id':'missing'},headers=self.headers).status_code,400)

    def test_actionable_errors_never_expose_provider_secrets(self):
        from urllib.error import HTTPError, URLError
        cases = [(HTTPError('https://private.invalid',401,'secret-key',{},None), '拒绝访问'),
                 (HTTPError('https://private.invalid',429,'secret-key',{},None), '限流'),
                 (URLError('secret-key'), '无法连接'),
                 (TimeoutError('secret-key'), '超时')]
        for exc, expected in cases:
            with patch('ai_service.request_json', side_effect=exc):
                response = self.answer()
            self.assertEqual(response.status_code,400)
            self.assertIn(expected, response.json['error'])
            self.assertNotIn('secret-key', response.json['error'])
        with patch('ai_service.request_json', side_effect=ai_service.AIUnavailable('AI 回答未生成完整')):
            self.assertIn('未生成完整', self.answer().json['error'])

    def test_ai_condition_assessment_prefill_and_confirmation(self):
        with patch('ai_service.request_json', return_value=self.answer_output()):
            answer = self.answer().json
        payload = {'question':'What is required?', 'background':'I have 32 credits.',
                   'answer_id':answer['id'], 'automatic_evidence':True, 'ai_assess':True}
        output = {'conditions':[
            {'label':'30 credits', 'source_indices':[0], 'value':'32 credits', 'reason':'32 >= 30',
             'status':'met','user_quotes':['32 credits']},
            {'label':'Supervisor', 'source_indices':[0], 'value':'', 'reason':'No information',
             'status':'missing','user_quotes':[]}]}
        with patch('ai_service.request_json',return_value=output) as model:
            self.assertEqual(self.client.post(self.path+'/review',json=payload,headers=self.headers).status_code,400)
            model.assert_not_called()
            review = self.client.post(self.path+'/review',json={**payload,'consent':True},headers=self.headers)
        self.assertEqual(review.status_code,201)
        record = review.json
        self.assertTrue(record['ai_assessed'])
        self.assertFalse(record['ai_reviewed'])
        self.assertEqual(record['checks'][0]['value'],'32 credits')
        self.assertEqual(record['checks'][0]['ai_suggested_status'],'met')
        self.assertEqual(record['checks'][0]['status'],'unresolved')
        verification = {'background':payload['background'], 'scope_confirmed':False,
                        'checks':[{'id':c['id'],'value':c['value'],'reason':c['reason'],
                                   'status':c['ai_suggested_status']} for c in record['checks']]}
        summary = self.client.post('/api/sessions/'+record['id']+'/verify-document',json=verification,headers=self.headers)
        self.assertEqual(summary.status_code,201)
        self.assertFalse(summary.json['ai_reviewed'])
        self.assertEqual(summary.json['opened_sources'],[])
        self.assertEqual(summary.json['checks'][0]['pending_status'],'met')
        self.assertEqual(summary.json['checks'][0]['status'],'unresolved')
        exported = self.client.get('/api/sessions/'+summary.json['id']+'/export').get_data(as_text=True)
        self.assertIn('初步判断（未经人工确认）',exported)
        for entry in verification['checks']:
            entry['confirmed'] = True
        confirmed = self.client.post('/api/sessions/'+record['id']+'/verify-document',json=verification,headers=self.headers)
        self.assertEqual(confirmed.status_code,201)
        self.assertTrue(confirmed.json['ai_reviewed'])
        self.assertEqual(confirmed.json['checks'][0]['status'],'met')
        self.assertTrue(confirmed.json['checks'][0]['user_confirmed'])
        self.assertEqual(confirmed.json['opened_sources'],[])
        self.assertFalse(confirmed.json['scope_confirmed'])
        self.assertNotIn('pending_status',confirmed.json['checks'][0])

        sent = model.call_args.args[1]
        self.assertEqual(sent['confirmed_background'],payload['background'])
        self.assertEqual(sent['previous_answer'],answer['claims'])
        # Unknown personal facts cannot support a definite assessment.
        output['conditions'][0]['user_quotes']=['invented personal evidence']
        with patch('ai_service.request_json',return_value=output):
            changed = self.client.post(self.path+'/review',json={**payload,'consent':True},headers=self.headers)
        self.assertEqual(changed.json['checks'][0]['ai_suggested_status'],'unresolved')
        output['conditions'][0]['source_indices']=[999]
        with patch('ai_service.request_json',return_value=output):
            self.assertEqual(self.client.post(self.path+'/review',json={**payload,'consent':True},headers=self.headers).status_code,400)

    def test_response_language_reaches_model_without_rewriting_question(self):
        with patch('ai_service.request_json',return_value=self.answer_output()) as model:
            result = self.answer(question='我有32学分，满足申请条件吗？',language='en')
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.json['language'],'en')
        self.assertEqual(model.call_args.args[1]['response_language'],'English')
        self.assertEqual(model.call_args.args[1]['question'],'我有32学分，满足申请条件吗？')
        with patch('ai_service.request_json',return_value=self.output) as model:
            self.assertEqual(self.draft({**self.body,'language':'en'}).status_code,200)
        self.assertEqual(model.call_args.args[1]['response_language'],'English')

    def answer_output(self):
        return {'interpretation':'What are the application requirements?', 'status':'answered',
                'claims':[{'text':'30 credits and a supervisor are required.','source_indices':[0]}],
                'missing_information':[]}

    def answer(self, **changes):
        return self.client.post(self.path+'/ai-answer',json={'question':'What is required?', 'consent':True,**changes},headers=self.headers)

    def test_answer_citations_saved_snapshot_and_isolation(self):
        with patch('ai_service.request_json',return_value=self.answer_output()) as model:
            answer=self.answer()
        self.assertEqual(answer.status_code,200)
        self.assertEqual(answer.json['sources'][0]['text'],self.doc['passages'][0]['text'])
        self.assertFalse(answer.json['partial_document'])
        sent=model.call_args.args[1]
        self.assertEqual(len(sent['passages']),2)
        self.assertNotIn('background',sent)
        payload={'question':'What is required?','passages':[0],'background':'Checking', 'answer_id':answer.json['id']}
        review=self.client.post(self.path+'/review',json=payload,headers=self.headers)
        self.assertEqual(review.status_code,201)
        self.assertEqual(review.json['ai_answer']['claims'],answer.json['claims'])
        self.assertEqual(self.client.post(self.path+'/review',json={**payload,'question':'another'},headers=self.headers).status_code,400)
        other=self.app.test_client(); headers={'X-CSRF-Token':other.get('/api/bootstrap').json['token']}
        self.assertEqual(other.post(self.path+'/ai-answer',json={'question':'test','consent':True},headers=headers).status_code,404)
        with other.session_transaction() as session:
            owner=session['visitor']
        other_doc=documents.save(owner,'other.txt',self.doc['passages'])
        self.assertEqual(other.post('/api/documents/'+other_doc['id']+'/review',json=payload,headers=headers).status_code,400)
        self.client.delete(self.path,headers=self.headers)
        exported=self.client.get('/api/sessions/'+review.json['id']+'/export?lang=en').get_data(as_text=True)
        self.assertIn('30 credits and a supervisor',exported)
        self.assertIn('Applicants need 30 credits',exported)

    def test_answer_insufficient_and_invalid_response(self):
        valid={'interpretation':'A deadline question', 'status':'insufficient','claims':[], 'missing_information':['No deadline in the supplied passages.']}
        with patch('ai_service.request_json',return_value=valid):
            result=self.answer()
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.json['sources'],[])
        for output in [{**valid,'missing_information':[]}, {**valid,'status':'answered'},
                       {**self.answer_output(),'claims':[{'text':'invented','source_indices':[99]}]},
                       {**self.answer_output(),'claims':[{'text':'invented','source_indices':[True]}]}]:
            with patch('ai_service.request_json',return_value=output):
                self.assertEqual(self.answer().status_code,400)

    def test_answer_consent_disabled_and_csrf(self):
        with patch('ai_service.request_json') as model:
            self.assertEqual(self.answer(consent=False).status_code,400)
            self.assertEqual(self.client.post(self.path+'/ai-answer',json={'question':'test','consent':True}).status_code,403)
            with patch.dict(os.environ,{'AI_ENABLED':'0'}):
                self.assertEqual(self.answer().status_code,400)
            model.assert_not_called()

    def test_answer_long_document_context_is_bounded(self):
        long_doc={'id':self.doc['id'],'name':'long.txt','passages':[
            {'kind':'paragraph','number':i+1,'text':('x'*698+'!!')} for i in range(100)]}
        output={'interpretation':'question', 'status':'insufficient','claims':[], 'missing_information':['Need more evidence']}
        with patch('ai_service.request_json',return_value=output) as model:
            result=ai_service.answer_question(self.owner,'question',long_doc)
        sent=model.call_args.args[1]
        self.assertTrue(result['partial_document'])
        self.assertLessEqual(sum(len(p['text']) for p in sent['passages']),24000)
        self.assertLessEqual(len(sent['passages']),80)

    def test_public_config_rejects_unsafe_endpoints(self):
        for base in ['http://model.example', 'https://user:pass@example.com', 'https://example.com?key=x']:
            with patch.dict(os.environ, {'AI_BASE_URL':base}):
                self.assertFalse(ai_service.public_config()['enabled'])


if __name__=='__main__':
    unittest.main()
