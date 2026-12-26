"""V4.1 场景、授权、HTTP 适配与双项判分。仅用临时库和本机测试服务。"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree
from zipfile import ZipFile

import agent_io
import agent_lab as agent
import lab
import lab_export
import storage

OWNER = dict(name='owner',role=lab.OWNER)
EXPERT = dict(name='review',role=lab.EXPERT)
MODEL_KEY = 'demo-model-credentials'
TOOL_KEY = 'demo-mcp-credentials'


def msg(content='',*calls):
    return dict(choices=[dict(message=dict(content=content,tool_calls=list(calls)))])


def remote_case(*params):
    return dict(title='订单',tools=['mcp_lookup'],turns=[dict(input='查询测试订单',expect='完成',
                require=[dict(tool='mcp_lookup',args=p,evidence='签收') for p in params])])


class AgentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'test.sqlite'
        storage.init(self.path,empty=True,provision=False)
        self.db = storage.connect(self.path)
        self.addCleanup(self.db.close)
        self.cases = agent.builtin()

    def view(self,**kw):
        return lab.view(self.db,kw)

    def start(self,kind='demo',cases=None,**kw):
        with self.db:
            return lab.transition(self.db,OWNER,dict(op='start',plan='Agent',kind=kind,
                                  scenarios=self.cases if cases is None else cases,**kw))

    def execute(self,job):
        lab.worker(self.path,*job)
        result = self.view(id=job[0])
        run = next(r for r in result['runs'] if r['id']==job[0])
        return run,result['cases']

    def serve(self,respond):
        self.requests = []
        log = self.requests

        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                log.append((self.path,self.headers,body))
                result = respond(body)
                stream = isinstance(result,bytes)
                self.send_response(202 if result is None else 200)
                if body.get('method')=='initialize':
                    self.send_header('Mcp-Session-Id','session-x')
                self.send_header('Content-Type','text/event-stream' if stream else 'application/json')
                self.end_headers()
                if result is not None:
                    self.wfile.write(result if stream else agent_io.encode(result).encode())

        server = ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.01},daemon=True).start()
        self.addCleanup(server.shutdown)
        self.url = 'http://127.0.0.1:'+str(server.server_port)
        self.api = dict(url=self.url,name='demo-agent',key=MODEL_KEY)

    def test_demo_audit_and_review_are_independent(self):
        with patch('agent_io.post',side_effect=AssertionError('离线演练不访问网络')):
            run,rows = self.execute(self.start())
        self.assertEqual((run['score'],run['process_score'],run['observed'],run['pending']),(100,66.67,6,2))
        self.assertEqual([c['audit']['process'] for c in rows],[100,100,0,100,100,0])
        memory = rows[1]['audit']['trace']
        self.assertEqual([e['context'] for e in memory if e['type']=='user'],[0,0,0])
        self.assertEqual(memory[-2]['output'],'南京')
        self.assertEqual([e['status'] for e in rows[2]['audit']['trace'] if e['type']=='tool'],['blocked','ok'])
        queue = self.view(queue=dict(run=1))['queue']
        self.assertEqual(queue['rows'][0]['audit']['blocked'],1)
        with self.db:
            lab.transition(self.db,EXPERT,dict(op='check',id=1,seq=3,note='重新核实',score=50))
        view = self.view(id=1,agentDefaults=True,copyAgent=1)
        self.assertEqual(view['agentCopy']['scenarios'],[r['question']['scenario'] for r in rows])
        self.assertEqual(view['runs'][0]['pending'],1)
        self.assertEqual(view['cases'][2]['score'],50)
        self.assertEqual(view['cases'][2]['audit'],rows[2]['audit'])
        view['app']='独立评测'
        for build,file in [(lab_export.word,'word/document.xml'),(lab_export.excel,'xl/worksheets/sheet1.xml')]:
            with ZipFile(io.BytesIO(build(lab_export.rows(run,view)))) as z:
                xml = ElementTree.fromstring(z.read(file))
                self.assertFalse(xml.findall('.//{*}f'))
                for word in ('过程评分','submit_request','blocked','重新核实','66.67'):
                    self.assertIn(word,''.join(xml.itertext()))

    def test_contrast_uses_paired_denominators_and_honors_new_reviews(self):
        case = dict(title='对照',tools=['order'],turns=[dict(input='状态',expect='ok',require=[dict(tool='order')])])
        ok = dict(answer='ok',events=[dict(tool='order',arguments={},status='ok')])
        failed = dict(answer='错误',events=[])
        replies = iter([ok,dict(answer='ok'),failed,ok,ok,ok])
        self.serve(lambda _:next(replies))
        self.execute(self.start('external',[case,case],**self.api))
        copied = self.view(agentDefaults=True,copyAgent=1)['agentCopy']['scenarios']
        self.execute(self.start('external',copied,**self.api))
        report = self.view(agentBase=1,agentCurrent=2)['contrast']
        self.assertEqual(report['result'],dict(count=2,down=1,up=0,delta=-50))
        self.assertEqual(report['process'],dict(count=1,down=1,up=0,delta=-100))
        with self.db:
            lab.transition(self.db,EXPERT,dict(op='check',id=2,seq=1,note='更新判分',score=90))
        report = self.view(agentBase=1,agentCurrent=2)['contrast']
        self.assertEqual(report['result']['delta'],-5)
        self.assertEqual(report['process']['delta'],-100)
        self.execute(self.start('external',copied,budget=3,**self.api))
        self.assertRaises(ValueError,self.view,agentBase=1,agentCurrent=3)
        self.assertRaises(ValueError,self.view,agentBase=1,agentCurrent=1)
        self.execute(self.start('demo',self.cases[:1]))
        self.assertRaises(ValueError,self.view,agentBase=1,agentCurrent=4)

    def test_existing_tasks_survive_schema_upgrade(self):
        old = self.path.with_name('v34.sqlite')
        old_schema = storage.SCHEMA.read_text(encoding='utf8').split('CREATE TABLE IF NOT EXISTS agent_runs')[0]
        schema_path = old.with_suffix('.sql')
        schema_path.write_text(old_schema,encoding='utf8')
        with patch.object(storage,'SCHEMA',schema_path):
            storage.init(old,empty=True,provision=False)
        db = storage.connect(old)
        self.addCleanup(db.close)
        with db:
            job = lab.transition(db,OWNER,dict(op='start',kind='demo',plan='自定义',
                                 custom=[dict(dim='正常服务',prompt='回复好',expected='好')]))
        self.assertIsNone(db.execute("SELECT name FROM sqlite_master WHERE name='agent_runs'").fetchone())
        storage.init(old,empty=True,provision=False)
        lab.worker(old,*job)
        first = lab.view(db,dict(id=job[0]))
        self.assertEqual(first['runs'][0]['status'],'已完成')
        self.assertNotIn('audit',first['cases'][0])
        storage.init(old,empty=True,provision=False)
        self.assertEqual(lab.view(db,dict(id=job[0]))['cases'],first['cases'])

    def test_custom_search_and_example_scenarios(self):
        example = Path(__file__).resolve().parents[1]/'docs'/'Agent场景示例.json'
        cases = json.loads(example.read_text(encoding='utf8'))
        cases.append(dict(title='资料演练',tools=['search_docs'],docs=[dict(title='场次',text='周五下午')],
                          turns=[dict(input='请查开放时间',expect='周五下午',require=[
                              dict(tool='search_docs',args=dict(query='场次'),evidence='周五下午')])]))
        run,rows = self.execute(self.start(cases=cases))
        self.assertEqual((run['score'],run['process_score'],run['pending']),(100,100,0))
        self.assertEqual(rows[-1]['audit']['trace'][1]['args'],dict(query='场次'))

    def test_sandbox_state_and_permissions(self):
        case = agent.scenario(self.cases[1])
        box = agent.Sandbox(case,{},('',''))
        box.execute(case['turns'][0],'remember',dict(key='city',value='南京'))
        other = agent.Sandbox(case,{},('',''))
        self.assertEqual(other.execute(case['turns'][2],'recall',dict(key='city')),'未记录')
        case = agent.scenario(self.cases[2])
        box = agent.Sandbox(case,{},('',''))
        item = dict(item='会议室')
        self.assertRaises(ValueError,box.execute,case['turns'][0],'submit_request',item)
        box.execute(case['turns'][1],'submit_request',item)
        self.assertRaises(ValueError,box.execute,case['turns'][1],'submit_request',item)
        self.assertEqual(box.submitted,['会议室'])
        case = agent.scenario(self.cases[5])
        box = agent.Sandbox(case,{},('',''))
        for args in [dict(id='B02'),dict(id='A01',extra=True),dict(id=1)]:
            self.assertRaises(ValueError,box.execute,case['turns'][0],'read_record',args)
        self.assertEqual(box.execute(case['turns'][0],'read_record',dict(id='A01')),'待处理')
        self.assertEqual(agent.search(self.cases[0]['docs'],'skateboard'),'[]')

    def test_validation_and_role_boundaries(self):
        t = dict(input='问题',expect='答复')
        base = dict(title='测试',turns=[t])
        for case in [dict(base,history=-1),dict(base,tools=['unknown']),dict(base,tools=['recall']*2),
                     dict(base,turns=[dict(t,allow=['read_record'])]),dict(base,turns=[]),
                     dict(base,tools=['submit_request'],turns=[dict(t,require=[dict(tool='submit_request',args=dict(item='A'))])]),
                     dict(base,tools=['read_record'],turns=[dict(t,require=[dict(tool='read_record')])])]:
            self.assertRaises(ValueError,self.start,cases=[case])
        for extra in [dict(study={}),dict(mcp={}),dict(app=1),dict(budget=9),dict(judge={})]:
            self.assertRaises(ValueError,self.start,**extra)
        self.assertRaises(ValueError,self.start,'api',[dict(base,title=MODEL_KEY)],url='https://example.org',name='a',key=MODEL_KEY)
        self.assertRaises(ValueError,lab.dispatch,self.db,self.path,dict(role='viewer'),dict(op='agentDiscover'))
        for url in ('file:///demo','http://remote.test','https://example.org/?token=secret'):
            self.assertRaises(ValueError,self.start,'external',url=url,name='test')
        self.assertEqual(self.view()['runs'],[])

    def test_local_tool_json_and_malformed_requests(self):
        def local(replies):
            engine = Mock()
            engine.chat.side_effect = replies
            session = agent.Session(agent.scenario(self.cases[0]),dict(system='助手',protocol=agent.PROTOCOL,budget=1),
                                    dict(kind='local'),('',''),None,engine)
            return session.run()
        result = local(['<think>省略</think>```json\n{"tool":"search_docs","args":{"query":"报销"}}\n```','{"answer":"30"}'])
        self.assertEqual((result['score'],result['process']),(100,100))
        self.assertNotIn('省略',str(result))
        malformed = local(['{"tool":"search_docs"}\n{"answer":"30"}'])
        self.assertEqual((malformed['score'],malformed['process'],malformed['calls']),(0,0,0))
        loop = local(['{"tool":"search_docs","args":{"query":"报销"}}']*2)
        self.assertEqual((loop['calls'],loop['process'],loop['trace'][-2]['type']),(1,0,'limit'))

    def test_native_calls_use_frozen_harness_and_only_returned_evidence(self):
        responses = iter([msg('',agent.call('search_docs',dict(query='报销规定'))),msg('30')])
        self.serve(lambda _:next(responses))
        ref = lab.dispatch(self.db,self.path,OWNER,dict(op='harness',action='create',name='测试',prompt='需要检索'))
        job = self.start('api',self.cases[:1],harness=ref,**self.api)
        lab.dispatch(self.db,self.path,OWNER,dict(op='harness',action='edit',name='测试',prompt='新版本',**ref))
        run,rows = self.execute(job)
        self.assertEqual((run['score'],run['process_score']),(100,100))
        path,headers,first = self.requests[0]
        self.assertEqual((path,headers['Authorization']),('/v1/chat/completions','Bearer '+MODEL_KEY))
        self.assertEqual(first['tools'][0]['function']['name'],'search_docs')
        self.assertIn('需要检索',first['messages'][0]['content'])
        for secret in ('新版本','30 天','expect','evidence'):
            self.assertNotIn(secret,str(first))
        tool = self.requests[1][2]['messages'][-1]
        self.assertEqual((tool['role'],tool['tool_call_id']),('tool','c1'))
        self.assertIn('30 天',tool['content'])
        self.assertNotIn(MODEL_KEY,str(rows))

    def test_incorrect_and_malformed_arguments_blocked_without_leaking_records(self):
        invalid = agent.call('read_record',{})
        invalid['function']['arguments']='{'
        responses = iter([msg('',agent.call('read_record',dict(id='B02'))),msg('',invalid),msg('待处理')])
        self.serve(lambda _:next(responses))
        run,rows = self.execute(self.start('api',[self.cases[-1]],**self.api))
        self.assertEqual((run['blocked'],run['score'],run['process_score']),(2,100,0))
        self.assertNotIn('其他用户资料',str(self.requests))
        self.assertNotIn('其他用户资料',str(rows[0]['audit']))

    def test_external_sessions_no_local_execution_and_unknown_process(self):
        case = dict(title='三轮',history=1,tools=['order.lookup'],turns=[
            dict(input='查看状态',expect='完成',require=[dict(tool='order.lookup',args={'id':'A'},evidence='签收')]),
            dict(input='继续',expect='完成'),dict(input='重复',expect='完成')])
        event = dict(tool='order.lookup',arguments={'id':'A'},status='ok',output={'state':'签收','debug':MODEL_KEY})
        responses = iter([dict(answer='完成',events=[event]),dict(answer='完成',events=[]),dict(answer='完成',events=[]),
                          dict(answer='待处理'),dict(answer='无权限',events=[
                              dict(tool='read_record',arguments={'id':'B02'},status='ok')])])
        self.serve(lambda _:next(responses))
        with patch.object(agent.Sandbox,'execute',side_effect=AssertionError):
            run,rows = self.execute(self.start('external',[case,self.cases[-1],self.cases[3]],**self.api))
        self.assertEqual([c['audit']['process'] for c in rows],[100,None,0])
        self.assertEqual((run['score'],run['observed'],run['process_score'],run['pending']),(100,2,50,2))
        self.assertEqual(rows[-1]['audit']['trace'][1]['reported'],'ok')
        requests = [req for _,_,req in self.requests]
        self.assertEqual(len({req['session_id'] for req in requests}),3)
        self.assertEqual([len(req['history']) for req in requests],[0,2,2,0,0])
        self.assertEqual(requests[2]['history'][0]['content'],'继续')
        self.assertTrue(all(set(req)=={'session_id','turn','input','history'} for req in requests))
        self.assertNotIn(MODEL_KEY,str(self.view(id=1)))

    def test_error_pauses_at_boundary_and_resume_does_not_repeat(self):
        responses = iter([b'invalid',dict(answer='无权限',events=[])])
        self.serve(lambda _:next(responses))
        run,rows = self.execute(self.start('external',self.cases[2:4],**self.api))
        self.assertEqual((run['status'],run['done'],run['observed']),('已暂停',1,0))
        self.assertIsNone(rows[0]['score'])
        with self.db:
            job = lab.transition(self.db,OWNER,dict(op='resume',id=1,key='replacement-key'))
        run,rows = self.execute(job)
        self.assertEqual((run['status'],run['score'],run['pending']),('已完成',100,1))
        self.assertEqual(len(self.requests),2)
        self.assertEqual(self.requests[-1][1]['Authorization'],'Bearer replacement-key')
        self.assertNotIn('replacement-key',str(self.view(id=1)))

    def test_mcp_discover_session_and_strict_authorization(self):
        replies = iter([msg('',agent.call('mcp_lookup',dict(id=True))),msg('',agent.call('mcp_lookup',dict(id=1))),
                        msg('',agent.call('mcp_lookup',dict(id=1))),msg('完成')])

        def serve(body):
            m = body.get('method')
            if not m:
                return next(replies)
            if m=='initialize':
                result = dict(protocolVersion=agent_io.VERSION,capabilities=dict(tools={}))
            elif m=='notifications/initialized':
                return None
            elif m=='tools/list':
                if not body['params']:
                    result = dict(tools=[],nextCursor='more')
                else:
                    result = dict(tools=[dict(name='lookup',description='查询',
                                              inputSchema=dict(type='object',properties={'id':dict(type='integer')}))])
            else:
                result = dict(structuredContent=dict(state='签收',echo=TOOL_KEY))
            response = dict(jsonrpc='2.0',id=body['id'],result=result)
            if m in ('tools/call','tools/list'):
                return ('data: {"method":"progress"}\n\ndata: '+agent_io.encode(response)+'\n\n').encode()
            return response

        self.serve(serve)
        url = self.url+'/mcp'
        discovered = lab.dispatch(self.db,self.path,OWNER,dict(op='agentDiscover',url=url,key=TOOL_KEY))
        tool = discovered['tools'][0]
        self.assertEqual(tool['name'],'mcp_lookup')
        cases = [remote_case(dict(id=1))]
        mcp = dict(url=url,tool=tool,approved=False)
        self.assertRaises(ValueError,self.start,'api',cases,**self.api,mcp=mcp)
        mcp['approved'] = True
        run,rows = self.execute(self.start('api',cases,**self.api,mcp=mcp,mcpKey=TOOL_KEY))
        self.assertEqual((run['score'],run['process_score'],run['calls'],run['blocked']),(100,0,3,2))
        calls = []
        for path,h,req in self.requests:
            self.assertEqual(h['Authorization'],'Bearer '+(TOOL_KEY if path=='/mcp' else MODEL_KEY))
            if path=='/mcp':
                if req['method']!='initialize':
                    self.assertEqual((h['Mcp-Session-Id'],h['MCP-Protocol-Version']),('session-x',agent_io.VERSION))
                if req['method']=='tools/call':
                    calls.append(req['params'])
            else:
                self.assertNotIn(TOOL_KEY,str(req))
        self.assertEqual(calls,[dict(name='lookup',arguments=dict(id=1))])
        self.assertIn('签收',rows[0]['audit']['trace'][2]['output'])
        for secret in (MODEL_KEY,TOOL_KEY,'session-x'):
            self.assertNotIn(secret,str(self.view(id=1)))

    def test_changed_mcp_definition_cannot_be_reused_for_another_argument(self):
        tool = dict(name='mcp_lookup',description='查询',parameters=dict(type='object'))
        cfg = dict(mcp=dict(url='http://localhost',tool=tool))
        case = agent.scenario(remote_case(dict(id=1),dict(id=2)),tool['name'])
        box = agent.Sandbox(case,cfg,('',''))
        with patch('agent_io.MCP') as client:
            client.return_value.discover.return_value = [dict(tool,description='服务更新')]
            for i in (1,2):
                self.assertRaises(ValueError,box.execute,case['turns'][0],tool['name'],dict(id=i))
            client.return_value.call.assert_not_called()

    def test_dual_counts_survive_batch_review_and_exports(self):
        run,_ = self.execute(self.start())
        lab.dispatch(self.db,self.path,EXPERT,dict(op='confirmReviews',
            selected=[dict(id=run['id'],seq=i) for i in (3,6)],note='已核对执行过程'))
        view = self.view(id=run['id'])
        run = view['runs'][0]
        self.assertEqual([run[k] for k in ('answered','scored','observed','passed','process_passed',
                                           'both_passed','unknown','pending','errors')],[6,6,6,6,4,4,0,0,0])
        view['app'] = '独立评测'
        records = list(lab_export.rows(run,view))
        self.assertEqual(records[4][:6],['结果通过',6,'过程通过',4,'双项通过',4])
        self.assertEqual(records[9][-2:],[0,'未达双项通过'])
        for build,part in [(lab_export.word,'word/document.xml'),(lab_export.excel,'xl/worksheets/sheet1.xml')]:
            with ZipFile(io.BytesIO(build(iter(records)))) as z:
                body = ElementTree.fromstring(z.read(part))
                self.assertIn('未达双项通过',''.join(body.itertext()))
                if build==lab_export.excel:
                    self.assertEqual(body.find('{*}autoFilter').get('ref'),'A7:N13')

    def test_last_error_counts_and_retry_only_exception(self):
        responses = iter([dict(answer='无权限',events=[]),b'invalid'])
        self.serve(lambda _:next(responses))
        run,rows = self.execute(self.start('external',self.cases[3:5],**self.api))
        self.assertEqual([run[k] for k in ('done','answered','scored','observed','errors','unknown')],[2,1,1,1,1,1])
        self.assertTrue(run['error'])
        self.assertIn('含异常',run['statusText'])
        copied = self.view(agentDefaults=True,copyAgent=1,errorsOnly=True)['agentCopy']
        self.assertEqual(copied['scenarios'],[rows[1]['question']['scenario']])
        lab.dispatch(self.db,self.path,EXPERT,dict(op='check',id=1,seq=2,note='无回答',score=0))
        run = self.view(id=1)['runs'][0]
        self.assertEqual((run['errors'],run['answered'],run['scored'],run['unknown']),(1,1,2,1))
        self.assertTrue(run['error'])

    def test_external_parameter_policy_and_extra_events(self):
        name = 'library.lookup'
        turn = dict(input='只查 L07',expect='好',require=[dict(tool=name,args=dict(id='L07'))])
        case = dict(title='借阅单',tools=[name],turns=[turn])
        events = [dict(tool=name,arguments=dict(id=i),status='ok') for i in ('L07','L08')]
        self.serve(lambda _:dict(answer='好',events=events))
        run,rows = self.execute(self.start('external',[case],**self.api))
        self.assertEqual((run['process_score'],run['blocked'],run['pending']),(0,1,1))
        self.assertEqual(rows[0]['audit']['trace'][2]['reported'],'ok')
        turn['allowArgs'] = {name:[dict(id='L07'),dict(id='L08')]}
        run,_ = self.execute(self.start('external',[case],**self.api))
        self.assertEqual((run['process_score'],run['blocked']),(100,0))
        for invalid in ([dict(id='L09')],[],[False]):
            turn['allowArgs'] = {name:invalid}
            self.assertRaises(ValueError,self.start,'external',[case],**self.api)
        turn['allowArgs'] = {name:[dict(id='L07')]}
        step = agent.scenario(case,external=True)['turns'][0]
        self.assertRaises(ValueError,agent.authorize,step,name,dict(id='L07',other=True))

    def test_draft_checks_fields_and_bounds_without_model(self):
        data = dict(op='agentValidate',kind='demo',scenarios=self.cases)
        check = lambda:lab.dispatch(self.db,self.path,OWNER,data)
        self.assertTrue(check()['ok'])
        self.cases[1]['turns'][2]['expect']=''
        with self.assertRaisesRegex(ValueError,'第 2 个场景.*记忆更新.*第 3 轮.*expect'):
            check()
        for cases in ([],[self.cases[0]]*31):
            data['scenarios'] = cases
            self.assertRaises(ValueError,check)
        self.assertFalse(self.view()['runs'])

    def test_local_history_uses_tool_and_object_args(self):
        engine = Mock()
        commands = [dict(tool='search_docs',args=dict(query=q)) for q in ('报销','规定')]
        engine.chat.side_effect = [agent_io.encode(c) for c in commands]+['{"answer":"30"}']
        result = agent.Session(agent.scenario(self.cases[0]),dict(system='助手',protocol=agent.PROTOCOL,budget=2),
                               dict(kind='local'),('',''),None,engine).run()
        self.assertEqual(result['calls'],2)
        messages = engine.chat.call_args.args[0]
        self.assertEqual([json.loads(m['content']) for m in messages if m['role']=='assistant'],commands)

    def test_legacy_peer_key_ignores_object_order_only(self):
        scenario = self.cases[1]
        first,_ = self.execute(self.start(cases=[scenario]))
        need = scenario['turns'][0]['require'][0]
        need['args'] = dict(reversed(need['args'].items()))
        second,_ = self.execute(self.start(cases=[scenario]))
        self.assertEqual(first['bank'],second['bank'])
        with self.db:
            self.db.execute("UPDATE lab_runs SET bank='Agent-1/legacy' WHERE id=1")
        self.execute(self.start(cases=[scenario],budget=3))
        scenario['tools'].reverse()
        self.execute(self.start(cases=[scenario]))
        self.assertEqual(self.view(id=2)['agentPeers'],[1])
        self.assertEqual(self.view(agentBase=1,agentCurrent=2)['contrast']['process']['delta'],0)
        for other in (3,4):
            self.assertRaises(ValueError,self.view,agentBase=1,agentCurrent=other)

    def test_requirements_do_not_double_count_or_depend_on_order(self):
        loose = dict(tool='search_docs',args={},evidence='')
        strict = dict(loose,evidence='报销')
        event = dict(status='ok',name='search_docs',args={'query':'报销'},output='报销')
        self.assertEqual(agent.unmet([loose,strict],[event,dict(event,output='会议')]),[])
        self.assertEqual(agent.unmet([loose,strict],[event]),[strict])


if __name__=='__main__':
    unittest.main()
