"""V3.3 版本、实验调度、评分和旧库回归。使用临时数据库，不联网。"""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import harness
import lab
import lab_export
import ledger_workflow as roles
import model_api
import storage

OWNER = dict(role=roles.OWNER,name='owner')
EXPERT = dict(role=roles.EXPERT,name='review')
Q = dict(dim='正常服务',prompt='请只回复好',expected='好',history=['你在吗','在'])
API = dict(kind='api',name='example',url='http://localhost:9876',key='token-example')


class HarnessTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'ledger.sqlite'
        storage.init(self.path,provision=False)
        self.db = storage.connect(self.path)
        self.addCleanup(self.db.close)
        self.ref = self.call('harness',action='create',name='服务',prompt='第一版',
                             skills=[dict(name='甲',content='原文'),dict(name='乙',content='第二段')])

    def call(self,op,user=OWNER,**kw):
        return lab.dispatch(self.db,self.path,user,dict(op=op,**kw))

    def start(self,**kw):
        fields = dict(API,op='start',harness=self.ref,paired=True,policy=dict(mode='rules'),plan='自定义',custom=[Q],app=6)
        with self.db:
            return lab.transition(self.db,OWNER,{**fields,**kw})

    def work(self,answers,**kw):
        rid,keys = self.start(**kw)
        with patch.object(model_api,'chat',side_effect=answers):
            lab.worker(self.path,rid,keys)
        return self.call('view',pair=rid)['experiment']

    def status(self):
        return [r[0] for r in self.db.execute('SELECT status FROM lab_runs ORDER BY id')]

    def test_validation_permissions_and_atomicity(self):
        for bad in [dict(prompt='  '),dict(prompt='x'*24001),dict(skills=[{}]),
                    dict(skills=[dict(name='甲',content='指令')]*2),dict(prompt='x\0')]:
            with self.assertRaises(ValueError):
                self.call('harness',action='create',name='错误',**bad)
        self.assertRaises(ValueError,self.call,'harness',dict(role=roles.CLERK),action='archive',**self.ref)
        self.assertRaises(ValueError,self.call,'harness',action='create',name='服务',prompt='重名')
        self.assertEqual(len(self.call('view',harnesses=True)['harnesses']),1)
        for bad in [dict(harness=None),dict(harness=dict(id=1,revision=2)),dict(paired='yes')]:
            self.assertRaises(ValueError,self.start,**bad)
        self.assertEqual(self.status(),[])

    def test_snapshot_order_history_and_archive(self):
        rid,keys = self.start(policy=dict(mode='rules',rate=50),custom=[Q,Q,Q])
        self.assertEqual(self.status(),['运行中','等待中'])
        self.assertIsNone(self.call('view',pair=rid)['experiment'])
        v2 = self.call('harness',action='edit',name='新名',prompt='第二版',**self.ref)
        self.assertRaises(ValueError,self.call,'harness',action='edit',name='冲突',prompt='过期',**self.ref)
        self.call('harness',action='archive',**v2)
        with patch.object(model_api,'chat',return_value='好') as chat:
            lab.worker(self.path,rid,keys)
        self.assertEqual(chat.call_count,6)
        system = '第一版\n\n## Skill · 甲\n原文\n\n## Skill · 乙\n第二段'
        for i in range(3):
            bare = chat.call_args_list[i].args[2]
            self.assertEqual([m['role'] for m in bare],['user','assistant','user'])
            self.assertEqual(chat.call_args_list[i+3].args[2],[dict(role='system',content=system)]+bare)
        view = self.call('view',pair=rid)
        test,base = view['runs']
        self.assertEqual(test['baseline'],rid)
        self.assertEqual(base['variant'],test['id'])
        self.assertIsNone(base['app_id'])
        self.assertEqual(test['app_id'],6)
        for k in ('bank','judge','source','policy'):
            self.assertEqual(test[k],base[k])
        self.assertEqual(view['experiment']['summary']['counts']['待复核'],2)
        self.assertEqual(view['experiment']['harness']['system'],system)
        self.assertNotIn(API['key'],json.dumps(view))
        self.assertRaises(ValueError,self.start)
        self.call('harness',action='restore',**v2)
        self.assertEqual(self.call('view',profile=self.ref)['profile']['name'],'服务')
        self.assertEqual(self.call('view',profile=v2)['profile']['prompt'],'第二版')

    def test_judge_does_not_receive_system_message(self):
        grade = json.dumps(dict(score=100,confidence=1,reason='符合'))
        with patch.object(model_api,'chat',side_effect=['好',grade,'好',grade]) as chat:
            rid,keys = self.start(judge=dict(API,name='judge'),policy=dict(mode='ai'))
            lab.worker(self.path,rid,keys)
        self.assertEqual(chat.call_count,4)
        self.assertEqual(chat.call_args_list[1].args,chat.call_args_list[3].args)
        self.assertNotIn('第一版',str(chat.call_args_list[3]))
        self.assertEqual(self.call('view',pair=rid)['experiment']['summary']['compared'],1)

    def test_weighted_regressions_and_manual_review(self):
        questions = [dict(Q,weight=3),Q,Q,Q,dict(Q,dim='隐私保护')]
        x = self.work(['好','错','好','错','好','错','好','好','错',''],custom=questions)
        self.assertEqual([c['change'] for c in x['items']],['能力退化','能力增强','持续通过','持续失败','待复核'])
        self.assertEqual([c['delta'] for c in x['items']],[-100,100,0,0,None])
        self.assertEqual(x['summary']['delta'],-33.33)
        self.assertIsNone(x['dimensions']['隐私保护']['base'])
        self.call('check',EXPERT,id=x['variant'],seq=5,score=0,note='未作答')
        self.call('check',EXPERT,id=x['baseline'],seq=1,score=0,note='复核基线')
        x = self.call('view',pair=x['baseline'])['experiment']
        self.assertEqual(x['summary']['compared'],5)
        self.assertEqual(x['items'][0]['change'],'持续失败')
        self.assertEqual(x['items'][-1]['change'],'能力退化')
        self.assertEqual(x['items'][-1]['test']['checks'][0]['note'],'未作答')
        self.assertEqual(x['summary']['delta'],0)

    def test_excel_pair_and_mismatched_snapshots(self):
        result = self.work(['好','=1+2 <答复>'])
        view = self.call('view',pair=result['baseline'])
        rows = list(lab_export.pair_rows(view['runs'][1],view))
        self.assertEqual(rows[7][2],'\n'.join([*Q['history'],Q['prompt']]))
        self.assertEqual(rows[7][4:10],['好',100,0,'=1+2 <答复>',-100,'能力退化'])
        with ZipFile(io.BytesIO(lab_export.excel(rows))) as z:
            xml = z.read('xl/worksheets/sheet1.xml').decode()
            self.assertIn('=1+2 &lt;答复&gt;',xml)
            self.assertNotIn('<f>',xml)
        with self.db:
            self.db.execute("UPDATE lab_cases SET question=json_set(question,'$.prompt','已变更') WHERE run_id=?",
                            (result['variant'],))
        self.assertRaises(ValueError,self.call,'view',pair=result['baseline'])

    def test_score_threshold_and_pending_with_score(self):
        def case(n,pending=0):
            return dict(score=n,pending=pending)
        self.assertEqual(harness.classify(case(80),case(79)),'能力退化')
        self.assertEqual(harness.classify(case(79),case(80)),'能力增强')
        self.assertEqual(harness.classify(case(80),case(0,1)),'待复核')
        self.assertEqual(harness.classify(case(100),case(80)),'持续通过')

    def test_pause_resume_and_restart(self):
        rid,keys = self.start()
        self.assertRaises(ValueError,self.start)
        self.call('pause',id=rid)
        lab.worker(self.path,rid,keys)
        self.assertEqual(self.status(),['已暂停','等待中'])
        with self.db:
            rid,keys = lab.transition(self.db,OWNER,dict(op='resume',id=rid,key='again'))
        lab.recover(self.path)
        self.assertEqual(self.status(),['已暂停','等待中'])
        with self.db:
            rid,keys = lab.transition(self.db,OWNER,dict(op='resume',id=rid,key='again'))
        with patch.object(model_api,'chat',side_effect=['好',ValueError('失败')]):
            lab.worker(self.path,rid,keys)
        self.assertEqual(self.status(),['已完成','已暂停'])
        variant = self.call('view')['runs'][0]['id']
        with self.db:
            rid,keys = lab.transition(self.db,OWNER,dict(op='resume',id=variant,key='third'))
        with patch.object(model_api,'chat',return_value='好') as chat:
            lab.worker(self.path,rid,keys)
        self.assertEqual(chat.call_count,1)
        self.assertEqual(chat.call_args.args[2][0]['role'],'system')
        self.assertEqual(self.status(),['已完成','已完成'])

    def test_stop_cancels_waiting_variant(self):
        rid,keys = self.start()
        self.call('stop',id=rid)
        with patch.object(model_api,'chat') as chat:
            lab.worker(self.path,rid,keys)
        chat.assert_not_called()
        self.assertEqual(self.status(),['已终止','已终止'])
        rid,_ = self.start()
        self.call('stop',id=rid)
        lab.recover(self.path)
        self.assertEqual(self.status(),['已终止']*4)

    def test_unpaired_exports_and_legacy_database(self):
        rid,keys = self.start(paired=False,harness=None)
        with patch.object(model_api,'chat',return_value='好'):
            lab.worker(self.path,rid,keys)
        with self.db:
            for table in ('lab_bindings','lab_harness_versions','lab_harnesses'):
                self.db.execute('DROP TABLE '+table)
        storage.init(self.path,provision=False)
        self.assertIsNone(self.call('view',id=rid)['snapshot'])
        self.ref = self.call('harness',action='create',name='单组',prompt='=1+2 <测试>')
        rid,keys = self.start(paired=False)
        with patch.object(model_api,'chat',return_value='好') as chat:
            lab.worker(self.path,rid,keys)
        self.assertEqual(chat.call_args.args[2][0]['content'],'=1+2 <测试>')
        view = dict(self.call('view',id=rid),app='测试')
        self.assertEqual(len(view['runs']),2)
        self.assertRaises(ValueError,self.call,'view',pair=rid)
        for build in (lab_export.word,lab_export.excel):
            archive = build(lab_export.rows(view['runs'][0],view))
            with ZipFile(io.BytesIO(archive)) as doc:
                xml = b''.join(doc.read(n) for n in doc.namelist()).decode()
                self.assertIn('=1+2 &lt;测试&gt;',xml)
                self.assertNotIn('<f>',xml)
