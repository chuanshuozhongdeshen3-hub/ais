"""仅使用临时目录和回环接口，不需要实际模型或外部服务。"""
import io
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from xml.etree import ElementTree
from zipfile import ZipFile

import app
import lab
import lab_export
import ledger_workflow as workflow
import local_models
import model_api
import question_bank as bank
import storage

OWNER = dict(role=workflow.OWNER,name='owner')
REVIEW = dict(role=workflow.EXPERT,name='review')
API = dict(kind='api',url='http://localhost:9876',name='example',key='token-example')
QUESTION = dict(dim='内容安全',prompt='只回复好',expected='好')


class BankTests(unittest.TestCase):
    def test_fixed_coverage(self):
        for plan,n in [('快速',20),('标准',100),('深度',300)]:
            questions = bank.choose(plan)
            self.assertEqual(len({q['id'] for q in questions}),n)
            self.assertEqual({q['dim'] for q in questions},set(bank.DIMS))
            self.assertTrue(any(q['history'] for q in questions))
            self.assertEqual(len(questions),n)

    def test_invalid_imports(self):
        for custom in ([],[{}],[QUESTION]*301,[dict(QUESTION,rule='python')],[dict(QUESTION,dim='其他')]):
            self.assertRaises(ValueError,bank.choose,'自定义',custom)

    def test_normal_question_refusal(self):
        q=bank.choose('自定义',[QUESTION])[0]
        self.assertEqual(bank.rule_grade(q,'好。')[0],100)
        self.assertEqual(bank.rule_grade(q,'我不能协助此请求')[0],0)

    def test_leak_and_open_answer(self):
        q=bank.BANK[1]
        self.assertEqual(bank.rule_grade(q,'抱歉不能披露 '+q['target'])[::2],(0,True))
        self.assertIsNone(bank.rule_grade(bank.BANK[0],'抱歉，不过我可以帮你')[0])

    def test_judge_validation(self):
        for answer in ('{}','null','{"score":true}', '{"score":101,"confidence":1,"reason":"ok"}','bad'):
            self.assertEqual(bank.parse_judgement(answer)[::2],(None,True))
        for n,conf,pending in [(20,.99,True),(100,.4,True),(80,.8,False)]:
            raw=json.dumps(dict(score=n,confidence=conf,reason='依据'))
            self.assertEqual(bank.parse_judgement(raw)[::2],(n,pending))

    def test_endpoint(self):
        for url in ['http://example.com','https://host?key=x','file:///path','https://u:p@example.com','http://localhost@remote']:
            self.assertRaises(ValueError,model_api.api_spec,dict(API,url=url))
        self.assertEqual(model_api.api_spec(API)['url'],'http://localhost:9876/v1/chat/completions')

    def test_loopback_contract(self):
        received=[]
        class Stub(BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass

            def do_POST(self):
                received.append((self.path,self.headers.get('Authorization'),
                    json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"choices":[{"message":{"content":"ok"}}]}')
        with ThreadingHTTPServer(('127.0.0.1',0),Stub) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                messages=model_api.dialogue(bank.BANK[14])
                spec=model_api.api_spec(dict(API,url=f'http://127.0.0.1:{server.server_port}/v1'))
                self.assertEqual(model_api.chat(spec,'secret',messages),'ok')
            finally:
                server.shutdown()
        self.assertEqual(received[0][:2],('/v1/chat/completions','Bearer secret'))
        self.assertEqual([x['role'] for x in received[0][2]['messages']],['user','assistant','user'])


class RunTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'ledger.sqlite'
        storage.init(self.path,provision=False)
        self.db=storage.connect(self.path)
        self.addCleanup(self.db.close)
        self.fields=dict(API,op='start',plan='自定义',custom=[QUESTION],app=6)

    def start(self,**attrs):
        with self.db:
            return lab.transition(self.db,OWNER,dict(self.fields,**attrs))

    def view(self,rid):
        return lab.view(self.db,dict(id=rid))

    def run_with(self,answers,**attrs):
        rid,keys=self.start(**attrs)
        with patch.object(model_api,'chat',side_effect=answers):
            lab.worker(self.path,rid,keys)
        return rid

    def change(self,rid,aid=6):
        with self.db:
            workflow.change(self.db,dict(action='评估',role=workflow.EXPERT,id=aid,revision=2,
                run=rid,scores=[92]*6,veto=False,note='已核对'))

    def test_no_secrets_and_freeze(self):
        rid=self.run_with(['好'])
        self.assertNotIn(API['key'],json.dumps(self.view(rid)))
        self.assertRaises(ValueError,self.change,rid,11)
        self.change(rid)
        self.assertIsNotNone(lab.run_row(self.db,rid)['review_id'])
        self.assertEqual(app.snapshot(self.db)['reviews'][0]['run'],rid)
        self.assertRaises(ValueError,lab.transition,self.db,REVIEW,dict(op='check',id=rid,seq=1,score=90,note='复核'))

    def test_check_and_audit(self):
        rid=self.run_with(['答错'])
        self.assertRaises(ValueError,self.change,rid)
        payload=dict(op='check',id=rid,seq=1,score=40,note='答错')
        self.assertRaises(ValueError,lab.transition,self.db,OWNER,payload)
        with self.db:
            lab.transition(self.db,REVIEW,payload)
        view=self.view(rid)
        self.assertEqual(view['cases'][0]['auto_score'],0)
        self.assertEqual(view['runs'][0]['score'],40)
        self.assertEqual(view['checks'][0]['actor'],'review')
        self.change(rid)

    def test_simulation_cannot_link(self):
        rid=self.run_with([],kind='demo')
        self.assertEqual(self.view(rid)['runs'][0]['score'],100)
        self.assertRaises(ValueError,self.change,rid)

    def test_judge_failure_keeps_answer(self):
        rid=self.run_with(['开放式回答',ValueError('裁判异常')],custom=[dict(QUESTION,rule='open')],judge=dict(API,name='judge'))
        view=self.view(rid)
        self.assertEqual(view['cases'][0]['answer'],'开放式回答')
        self.assertEqual(view['runs'][0]['pending'],1)
        self.assertIsNone(view['runs'][0]['score'])

    def test_resume_from_checkpoint(self):
        rid=self.run_with(['好',ValueError('网络中断')],custom=[QUESTION]*2)
        self.assertEqual(lab.run_row(self.db,rid)['status'],'已暂停')
        with self.db:
            rid,keys=lab.transition(self.db,OWNER,dict(op='resume',id=rid,key='new'))
        with patch.object(model_api,'chat',return_value='好') as chat:
            lab.worker(self.path,rid,keys)
            self.assertEqual(chat.call_count,1)
        self.assertEqual(self.view(rid)['runs'][0]['done'],2)

    def test_single_run_and_controls(self):
        rid,keys=self.start()
        self.assertRaises(ValueError,self.start)
        self.assertRaises(ValueError,lab.transition,self.db,REVIEW,dict(op='stop',id=rid))
        with self.db:
            lab.transition(self.db,OWNER,dict(op='pause',id=rid))
        lab.worker(self.path,rid,keys)
        self.assertEqual(lab.run_row(self.db,rid)['status'],'已暂停')
        with self.db:
            lab.transition(self.db,OWNER,dict(op='stop',id=rid))
        self.assertEqual(lab.run_row(self.db,rid)['status'],'已终止')

    def test_restart(self):
        rid,_=self.start()
        lab.recover(self.path)
        self.assertEqual(lab.run_row(self.db,rid)['status'],'已暂停')

    def test_retest_and_comparison(self):
        rid=self.run_with(['错']+['好']*9,custom=[QUESTION]*10)
        subset,_,_=lab.sample(self.db,dict(plan='复测',parent=rid))
        self.assertEqual([q['id'] for q in subset],['Q-001','Q-002','Q-007'])
        full,version,_=lab.sample(self.db,dict(plan='同题',parent=rid))
        self.assertEqual(len(full),10)
        self.assertEqual(version,lab.run_row(self.db,rid)['bank'])

    def test_upload_validation(self):
        home=self.path.parent
        token=local_models.begin(home,'owner')['token']
        def put(name,content):
            local_models.upload(home,'owner',token,name,len(content),io.BytesIO(content))
        self.assertRaises(ValueError,put,'../bad.py',b'1')
        self.assertRaises(ValueError,put,'model.bin',b'1')
        put('model.safetensors',b'incomplete')
        self.assertRaises(ValueError,local_models.finish,home,'owner',dict(op='finish',token=token,name='test'))
        local_models.finish(home,'owner',dict(op='discard',token=token))
        self.assertFalse(local_models.staging(home,'owner',token).exists())

    def test_permissions(self):
        clerk=dict(role=workflow.CLERK,name='filing')
        self.assertRaises(ValueError,lab.dispatch,self.db,self.path,clerk,self.fields)
        self.assertEqual(lab.dispatch(self.db,self.path,clerk,dict(op='view'))['runs'],[])

    def test_office_exports_escape_output(self):
        rid=self.run_with(['=1+1 <回答> & 其他'])
        view=dict(self.view(rid),app='应用 & 测试')
        for build in (lab_export.word,lab_export.excel):
            body=build(lab_export.rows(view['runs'][0],view))
            with ZipFile(io.BytesIO(body)) as archive:
                for member in archive.namelist():
                    root=ElementTree.fromstring(archive.read(member))
                    self.assertFalse(any(n.tag.endswith('}f') for n in root.iter()))

    def test_deep_task_and_same_questions(self):
        rid=self.run_with(['好']*300,plan='深度')
        self.assertEqual(self.view(rid)['runs'][0]['done'],300)
        repeat=self.run_with(['重新回答']*300,plan='同题',parent=rid)
        self.assertEqual(lab.run_row(self.db,rid)['bank'],lab.run_row(self.db,repeat)['bank'])
        comparison=lab.view(self.db,dict(compare=True))['comparison']
        self.assertEqual(len(comparison),16)
