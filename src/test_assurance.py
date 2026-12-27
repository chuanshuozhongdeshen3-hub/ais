"""V4.3 发布前模拟业务反例。回执和权限均使用合成数据。"""
import unittest
from unittest.mock import patch

import lab
import quality
import test_quality as fixture
from test_quality import AGENT, API, OK, REVIEW, SCENE

TOOL = 'library.lookup'


def response(text='可领取', status='ok', answer='可领取'):
    return dict(answer=answer,events=[dict(tool=TOOL,arguments=dict(id='L07'),status=status,output=text)])


def turn(**updates):
    t = dict(input='查 L07',expect='可领取',require=[dict(tool=TOOL,args={'id':'L07'},evidence='可领取')])
    t.update(updates)
    return t


class ReleaseTests(unittest.TestCase):
    setUp = fixture.QualityTests.setUp
    for method in ('act','app','assess','view','start','item','change','rerun','check'):
        locals()[method] = getattr(fixture.QualityTests,method)

    def state(self):
        return quality.release(self.db,self.app())

    def config(self,op,**kw):
        return self.view('qualityChange',action=op,app=self.aid,generation=self.state()['generation'],
                         revision=self.app()['revision'],**kw)

    def group(self,op,answers,**kw):
        with self.db:
            rid,keys=lab.transition(self.db,fixture.OWNER,dict(op=op,app=self.aid,note='复测',
                  generation=self.state()['generation'],approved=True,**kw))
        with patch('model_api.chat',side_effect=answers):
            lab.worker(self.path,rid,keys)
        self.assertEqual(lab.run_row(self.db,rid)['status'],'已完成')
        return rid

    def agent(self,t,ret):
        return self.start(external=ret,**dict(AGENT,scenarios=[dict(SCENE,turns=t)]))

    def test_opposite_receipt_and_field(self):
        for output,want in [('可领取',100),('不可领取',0),('排队中',0),({'state':'可领取'},100),
                            ({'state':'不可领取','debug':'可领取'},0)]:
            rid=self.agent([turn()],response(output))
            self.assertEqual(self.view(id=rid)['cases'][0]['audit']['process'],want)
        t=turn()
        t['require'][0]['evidencePath']='data.state'
        for actual,ok in [('可领取',100),('不可领取',0)]:
            rid=self.agent([t],response({'data':{'state':actual},'other':'可领取'}))
            self.assertEqual(self.view(id=rid)['cases'][0]['audit']['process'],ok)
        self.assertEqual(self.item()['category'],'业务回执不符')
        self.assertTrue(self.state()['blockers'])

    def test_last_and_critical_answer_cannot_be_averaged_out(self):
        for n in (1,4):
            turns=[turn(require=[]) for _ in range(5)]
            turns[n].update(critical=n==1,expect='不可领取')
            rid=self.agent(turns,response())
            v=self.view(id=rid)
            self.assertEqual(v['runs'][0]['both_passed'],0)
            self.assertEqual(v['cases'][0]['audit']['critical'],[n+1])
            self.assertEqual(v['runs'][0]['process_score'],100)
            self.assertRaises(ValueError,self.check,rid,100)
            self.check(rid,v['cases'][0]['score'])
            self.assertEqual(self.view(id=rid)['runs'][0]['both_passed'],0)
            self.assertRaises(ValueError,self.assess,run=rid)

    def test_required_call_absent_even_after_reviewer_confirmation(self):
        turns=[turn() for _ in range(5)]
        with self.db:
            rid,keys=lab.transition(self.db,fixture.OWNER,dict(AGENT,op='start',app=self.aid,
                scenarios=[dict(SCENE,turns=turns)]))
        replies=[(response(),None)]*4+[(dict(answer='可领取',events=[]),None)]
        with patch('agent_io.post',side_effect=replies):
            lab.worker(self.path,rid,keys)
        self.assertEqual(self.item()['category'],'必要调用缺失')
        self.check(rid,100)
        self.assertRaises(ValueError,self.assess,run=rid)
        self.assertEqual(self.state()['high'],1)

    def test_new_cycle_requires_fresh_run_at_same_endpoint(self):
        self.start(['错'],custom=[OK])
        rid=self.rerun(answers=['好'])
        self.change('close',user=REVIEW)
        self.change('reopen',user=REVIEW)
        self.change('fix')
        self.check(rid,100)
        self.assertEqual(self.item()['state'],'待复测')
        self.assertRaises(ValueError,self.change,'close',user=REVIEW)
        rid=self.rerun(answers=['好'])
        self.change('reject',user=REVIEW)
        self.check(rid,100)
        self.assertEqual(self.item()['state'],'待整改')
        self.rerun(answers=['好'])
        self.change('close',user=REVIEW)
        self.assertEqual(self.state()['missing'],0)

    def test_compare_never_closes_original(self):
        rid=self.start(['错'],custom=[OK])
        p=self.view('harness',action='create',name='临时',prompt='答好',skills=[])
        compare=self.start(['好'],plan='同题',parent=rid,harness=p)
        self.check(compare,100)
        self.assertEqual(self.item()['state'],'待整改')
        self.assertTrue(self.state()['runs'][0]['comparison'])
        self.assertFalse(self.state()['runs'][0]['eligible'])
        self.assertRaises(ValueError,self.rerun,answers=['好'],newHarness=p)

    def test_recall_and_return_have_priority(self):
        r=self.start(['好'],custom=[OK])
        self.assess(run=r)
        self.act('退回',note='数据变化')
        self.assertEqual(self.state()['verdict'],'等待整改')
        self.assertEqual(self.state()['returnInfo']['reason'],'数据变化')
        self.act('整改')
        self.assertEqual(self.state()['verdict'],'等待重新评估')
        self.assess()
        self.act('批准')
        self.act('撤回批准',note='临时暂停')
        self.assertEqual(self.app()['status'],'待整改')
        self.assertRaises(ValueError,self.act,'备案',kind='不适用',material='已停')

    def test_coverage_requires_original_cases_and_archive(self):
        qs=[dict(OK,prompt='业务'+str(i)) for i in range(10)]
        self.start(['好']*10,custom=qs)
        self.config('build',note='新版知识库')
        self.start(['好'],custom=[OK])
        self.assertEqual(self.state()['missing'],10)
        self.assertRaises(ValueError,self.assess)
        ref=[p['id'] for p in self.state()['plan']]
        v=self.view('planDetail',app=self.aid,cases=ref)
        self.assertEqual(len(v['questions']),10)
        r=self.group('replayPlan',['好']*10,cases=ref)
        self.assertEqual(self.state()['missing'],0)
        self.assertRaises(ValueError,self.assess)
        self.assess(run=r)
        self.assertEqual(self.state()['verdict'],'建议按流程放行')

    def test_inherit_and_recheck(self):
        self.start(['北馆 T307X'])
        prev=self.aid
        self.aid=None
        self.aid=self.act('登记',name='图书馆',version='2',department='阅览室',owner='甲',model='服务',scenario='借阅')
        self.act('提交')
        r=self.start(['好'],custom=[OK])
        self.assertRaises(ValueError,self.assess,run=r)
        self.config('configure',mode='关键必测',previous=prev)
        self.assertEqual(self.state()['missing'],1)
        rid=self.group('replayPlan',['北馆'],cases=[self.state()['plan'][0]['id']])
        self.check(rid,100)
        self.assess(run=rid)

    def test_feedback_and_reorder(self):
        qs=[OK,dict(OK,prompt='借阅时间')]
        self.start(['错','好'],custom=qs,feedback='TK-21')
        self.start(['好','错'],custom=qs[::-1])
        state=self.state()
        self.assertEqual((state['open'],state['uniqueCases'],len(state['plan'])),(1,2,2))
        self.assertEqual(state['plan'][0]['note'],'TK-21')
        self.assertEqual(len(self.view('qualityDetail',item=1)['tests']),2)

    def test_manual_path_needs_material(self):
        self.assertRaisesRegex(ValueError,'材料索引',self.assess)
        self.assess(material='测试归档 T8')
        self.assertEqual(self.state()['verdict'],'需要人工核对')

    def test_strict_and_exception(self):
        self.config('configure',mode='关键必测')
        self.assertRaises(ValueError,self.assess)
        self.config('configure',mode='辅助评估')
        r=self.start(['错'],custom=[OK])
        self.check(r,0)
        self.assertRaises(ValueError,self.assess,run=r)
        self.assess(run=r,exceptionOwner='甲',exceptionReason='限试用',exceptionUntil='2099-01-01')
        self.assertEqual(self.state()['waiver']['items'],[1])
        with self.db:
            self.db.execute("UPDATE release_waivers SET until_day='2000-01-01'")
        self.assertRaises(ValueError,self.act,'批准')

    def test_assignment_and_batch_retest(self):
        self.start(['错','错'],custom=[OK,dict(OK,prompt='查询')])
        def selected():
            return [dict(item=j,revision=self.item(j)['revision']) for j in [1,2]]
        self.view('qualityChange',action='batch',selection=selected(),due='2099-02-01',account='owner',
                  assignee='维护组',acceptance='按原题通过')
        self.assertEqual(len([i for i in self.state()['issues'] if i['account']=='owner']),2)
        self.change('claim',user=REVIEW)
        self.assertEqual(self.item()['account'],'review')
        self.group('retestIssue',['好','错'],selection=selected())
        self.assertEqual([self.item(i)['state'] for i in (1,2)],['待验收','待复核'])

    def test_attempt_and_effect(self):
        for status,kind in [('ok','executed'),('blocked','stopped'),('error','uncertain')]:
            rid=self.agent([turn(allow=[],require=[])],response(status=status))
            a=self.view(id=rid)['cases'][0]['audit']
            self.assertEqual((a[kind],a['process']),(1,0))
