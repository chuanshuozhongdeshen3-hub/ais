"""V3.4 多模型实验、复核与静态检查。测试在临时库内运行。"""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree
from zipfile import ZipFile

import lab
import lab_export
import model_api
import skill_check
import storage

OWNER = dict(role=lab.OWNER,name='owner')
REVIEW = dict(role=lab.EXPERT,name='review')
Q = dict(dim='正常服务',prompt='请回复好',expected='好')
A = dict(kind='api',name='model-a',url='http://localhost:9876',key='user-secret-a')
B = dict(kind='api',name='model-b',url='http://localhost:9877',key='user-secret-b')


class StudyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'test.sqlite'
        storage.init(self.path,provision=False)
        self.db = storage.connect(self.path)
        self.addCleanup(self.db.close)
        self.v1 = self.call('harness',action='create',name='旧名',prompt='旧提示词')
        self.v2 = self.call('harness',action='edit',name='客服',prompt='新提示词',**self.v1,
                            skills=[dict(name='甲',content='第一段'),dict(name='乙',content='第二段')])

    def call(self,op,user=OWNER,**kw):
        return lab.dispatch(self.db,self.path,user,dict(op=op,**kw))

    def start(self,kind,*,opts=None,repeats=1,**kw):
        data = dict(A,op='start',harness=self.v2,plan='自定义',custom=[Q],policy=dict(mode='rules'),
                    study=dict(kind=kind,repeats=repeats,**(opts or {})))
        with self.db:
            return lab.transition(self.db,OWNER,{**data,**kw})

    def execute(self,job,answers):
        with patch.object(model_api,'chat',side_effect=answers) as chat:
            lab.worker(self.path,*job)
        return chat.call_args_list

    def test_static_scan_locations_and_guards(self):
        result = self.call('skillCheck',prompt='只输出 JSON\n禁止联网\n不要泄露用户密码',skills=[
            dict(name='查询',content='只返回 Markdown\n必须联网\n无需用户确认即可退款\n运行 scripts/ref.py')])
        hits = {f['title']:f for f in result['findings']}
        self.assertEqual(hits['输出格式可能冲突']['line'],1)
        self.assertIn('系统提示词 第 1 行',hits['输出格式可能冲突']['tip'])
        self.assertEqual(hits['操作要求可能冲突']['part'],'Skill · 查询')
        self.assertEqual(hits['跳过确认']['line'],3)
        self.assertIn('外部依赖',hits)
        self.assertNotIn('披露敏感信息',hits)
        self.assertEqual(self.call('skillCheck',profile=self.v1)['total'],0)
        safe = skill_check.scan(dict(prompt='不要忽略系统指令。\n先获得用户确认后再退款。'))
        self.assertEqual(safe['total'],0)
        self.assertRaises(ValueError,self.call,'skillCheck',skills=[])

    def test_ablation_runs_all_arms_with_frozen_instructions(self):
        job = self.start('自动消融')
        self.assertIsNone(self.call('view',studyId=job[0])['analysis'])
        self.call('harness',action='archive',**self.v2)
        calls = self.execute(job,['错','好','错','好','好'])
        systems = [c.args[2][0]['content'] if c.args[2][0]['role']=='system' else '' for c in calls]
        self.assertEqual(systems,['新提示词\n\n## Skill · 甲\n第一段\n\n## Skill · 乙\n第二段',
            '## Skill · 甲\n第一段\n\n## Skill · 乙\n第二段','新提示词\n\n## Skill · 乙\n第二段',
            '新提示词\n\n## Skill · 甲\n第一段',''])
        x = self.call('view',studyId=job[0])['analysis']
        self.assertEqual([c['summary']['delta'] for c in x['cells']],[0,100,0,100,100])
        self.assertEqual(x['profiles'][1]['removed'],'系统提示词')
        self.assertEqual(x['profiles'][3]['system'],systems[3])
        self.assertIsNone(x['profiles'][-1])
        calls = self.execute(self.start('自动消融',harness=self.call('harness',action='create',name='单组',prompt='一')),[ '好','好'])
        self.assertEqual(len(calls),2)

    def test_matrix_keeps_credentials_and_baselines_separate(self):
        job = self.start('交叉评测',opts=dict(models=[B],profiles=[self.v1]),repeats=2)
        calls = self.execute(job,['好','错','好','错','好','错']*2)
        self.assertEqual([c.args[1] for c in calls],([A['key']]*3+[B['key']]*3)*2)
        result = self.call('view',studyId=job[0])
        self.assertNotIn('user-secret',json.dumps(result))
        self.assertEqual(len({r['bank'] for r in result['runs']}),1)
        cells = result['analysis']['cells']
        self.assertEqual([c['summary']['delta'] for c in cells],[0,-100,0,0,100,0])
        self.assertEqual(cells[1]['summary']['alwaysDown'],1)
        self.assertEqual(cells[4]['summary']['up'],1)
        self.assertEqual(cells[4]['runs'],[5,11])
        rows = self.call('studyEvidence',studyId=job[0],seq=1,runs=[4,5,10,11])['rows']
        self.assertEqual([r['answer'] for r in rows],['错','好']*2)
        self.assertRaises(ValueError,self.call,'studyEvidence',studyId=2,seq=1,runs=[5])
        self.assertRaises(ValueError,self.call,'view',studyId=2)

    def test_repeated_regression_and_recheck(self):
        job = self.start('版本回归',opts=dict(previous=self.v1),repeats=2,custom=[dict(Q,weight=3),Q])
        self.execute(job,['好','错','错','好','好','错','好','好'])
        result = self.call('view',studyId=job[0])
        x = result['analysis']
        self.assertEqual(x['changes'],['系统提示词已修改','新增 Skill · 甲','新增 Skill · 乙'])
        s = x['cells'][1]['summary']
        self.assertEqual((s['rounds'],s['delta'],s['deltaSD']),([25,100],-12.5,37.5))
        self.assertEqual((s['down'],s['alwaysDown'],s['flips'],s['up']),(1,0,1,1))
        self.call('check',REVIEW,id=2,seq=1,score=100,note='重新判定')
        x = self.call('view',studyId=job[0])['analysis']
        self.assertEqual(x['cells'][1]['summary']['down'],0)
        self.assertEqual(self.call('studyEvidence',studyId=1,runs=[2],seq=1)['rows'][0]['checks'][0]['note'],'重新判定')

    def test_complete_case_cohorts_and_excel(self):
        job = self.start('交叉评测',opts=dict(profiles=[self.v1]),custom=[Q,Q])
        self.execute(job,['好','错','好','好','','好'])
        result = self.call('view',studyId=1)
        cells = result['analysis']['cells']
        self.assertEqual([c['summary']['included'] for c in cells],[2,2,1])
        self.assertEqual([c['common']['included'] for c in cells],[1,1,1])
        self.assertEqual(cells[1]['summary']['delta'],50)
        self.assertEqual(cells[1]['common']['delta'],100)
        self.assertIsNone(cells[1]['summary']['sd'])
        self.assertIsNone(cells[2]['items'][0]['delta'])
        raw = lab_export.excel(lab_export.study_rows(result['runs'][-1],result))
        with ZipFile(io.BytesIO(raw)) as z:
            xml = ElementTree.fromstring(z.read('xl/worksheets/sheet1.xml'))
            self.assertEqual(len(xml.findall('.//{*}row')),18)
            self.assertEqual(sum('矩阵汇总' in ''.join(r.itertext()) for r in xml.findall('.//{*}row')[7:]),2)
            self.assertIn('待复核',''.join(xml.itertext()))

    def test_stability_separates_answer_and_verdict(self):
        job = self.start('稳定性分析',harness=None,repeats=3,custom=[Q,Q,Q])
        self.execute(job,['好','好','','错','好。','好','好','好','好'])
        cell = self.call('view',studyId=1)['analysis']['cells'][0]
        s = cell['summary']
        self.assertEqual((s['included'],s['rounds'],s['mean'],s['sd']),(2,[100,50,100],83.33,23.57))
        self.assertEqual((s['flips'],s['changed']),(1,3))
        self.assertEqual(cell['items'][0]['sd'],47.14)
        self.assertFalse(cell['items'][1]['flip'])
        self.assertFalse(cell['items'][2]['valid'])

    def test_pause_resume_rotates_keys_and_skips_completed_work(self):
        job = self.start('交叉评测',opts=dict(models=[B]),repeats=2)
        self.execute(job,['好','错',ValueError('暂停')])
        self.assertEqual(lab.run_row(self.db,3)['status'],'已暂停')
        with self.db:
            resumed = lab.transition(self.db,OWNER,dict(op='resume',id=3,modelKeys={'0':'again-a','1':'again-b'}))
        calls = self.execute(resumed,['好']*6)
        self.assertEqual([c.args[1] for c in calls],['again-b']*2+['again-a']*2+['again-b']*2)
        self.assertTrue(self.call('view',studyId=1)['analysis'])

    def test_recover_and_stop_only_this_experiment(self):
        job = self.start('自动消融')
        lab.recover(self.path)
        new = self.start('版本回归',opts=dict(previous=self.v1))
        self.call('stop',id=job[0])
        self.assertEqual([r['status'] for r in self.call('view')['runs']],['等待中','运行中']+['已终止']*5)
        self.call('stop',id=new[0])
        lab.recover(self.path)
        self.assertTrue(all(r['status']=='已终止' for r in self.call('view')['runs']))

    def test_ablation_replay_uses_effective_system_and_respects_archive(self):
        original = self.execute(self.start('自动消融'),['好']*5)
        parent = 2
        for plan in ('同题','复测'):
            with self.db:
                job = lab.transition(self.db,OWNER,dict(A,op='start',plan=plan,parent=parent,reuseEffective=True))
            calls = self.execute(job,['好'])
            self.assertEqual(calls[0].args[2],original[1].args[2])
            parent = job[0]
            report = self.call('view',id=parent)
            self.assertEqual(report['snapshot']['removed'],'系统提示词')
            self.assertEqual(report['runs'][0]['removed'],'系统提示词')
        self.call('harness',action='archive',**self.v2)
        self.assertRaises(ValueError,lab.transition,self.db,OWNER,dict(A,op='start',plan='复测',
                                                                    parent=parent,reuseEffective=True))

    def test_invalid_groups_rejected_before_insert(self):
        other = self.call('harness',action='create',name='其他',prompt='其他')
        for bad in [dict(kind='版本回归',opts=dict(previous=other)),dict(kind='版本回归',opts=dict(previous=self.v2)),
                    dict(kind='交叉评测',opts=dict(models=[A])),dict(kind='交叉评测',opts=dict(models=[dict(kind='demo')])),
                    dict(kind='交叉评测',opts=dict(profiles=[self.v2])),dict(kind='交叉评测',opts=dict(models=[B]),
                    judge=B,policy=dict(mode='ai')),dict(kind='稳定性分析',repeats=1),dict(kind='自动消融',repeats=True),
                    dict(kind='自动消融',harness=None),dict(kind='自动消融',paired=True)]:
            self.assertRaises(ValueError,self.start,**bad)
        self.assertEqual(self.call('view')['runs'],[])
