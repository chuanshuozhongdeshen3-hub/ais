"""在独立临时库中运行，不修改台账。python -m unittest -v"""
import sqlite3
import tempfile
import unittest
from pathlib import Path
import app


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        old=app.DB
        self.addCleanup(setattr,app,'DB',old)
        app.DB=Path(tmp.name)/'test.sqlite'
        app.init(empty=True,provision=False)
        self.db=app.connect()
        self.addCleanup(self.db.close)
        self.fields=dict(name='测试助手',version='1',owner='白',department='开发',model='模型',scenario='摘要')
        self.aid=0
        self.go('登记',**self.fields)

    def go(self,action,**kwargs):
        row=self.db.execute('select revision from apps where id=?',(self.aid,)).fetchone()
        cmd=dict(id=self.aid,revision=row[0] if row else None,role=app.RULES[action][0],action=action,
                 scores=[80]*6,veto=False,note='审核意见',due='2027-01-01',material='目录 01')
        cmd.update(kwargs)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            self.aid=app.change(self.db,cmd,'2026-12-22 10:00:00')
        return self.db.execute('select status from apps where id=?',(self.aid,)).fetchone()[0]

    def check_route(self,*actions):
        for a in actions:self.go(a)

    def test_01_weights(self):
        self.assertEqual(app.rating([80,70,70,80,75,75],False),(75,'中风险',False))

    def test_02_boundaries(self):
        for n,label in [(59,'高风险'),(60,'中风险'),(79,'中风险'),(80,'较低风险'),(89,'较低风险'),(90,'低风险')]:
            self.assertEqual(app.rating([n]*6,False),(n,label,n>=80))

    def test_03_invalid_scores(self):
        for xs in [[1]*5,[101]*6,[-1]*6,[True]*6,[1.5]*6]:
            self.assertRaises(ValueError,app.rating,xs,False)

    def test_04_veto(self):
        self.go('提交')
        self.assertEqual(self.go('评估',scores=[100]*6,veto=True),'待整改')

    def test_05_duplicate(self):
        self.assertRaises(sqlite3.IntegrityError,self.go,'登记',**self.fields)
        self.go('登记',**dict(self.fields,version='2'))
        self.assertEqual(len(app.snapshot(self.db)['apps']),2)

    def test_06_draft(self):
        self.assertRaises(ValueError,self.go,'修改',**dict(self.fields,model='  '))
        self.go('修改',**dict(self.fields,owner='新'))
        self.go('提交')
        self.assertRaises(ValueError,self.go,'修改',**self.fields)

    def test_07_role(self):
        self.assertRaises(ValueError,self.go,'提交',role=app.LEADER)

    def test_08_sequence(self):
        self.assertRaises(ValueError,self.go,'上线')
        self.assertRaises(ValueError,self.go,'批准')

    def test_09_revision(self):
        self.go('修改',**self.fields)
        self.assertRaises(ValueError,self.go,'提交',revision=1)

    def test_10_rollback(self):
        self.go('提交')
        self.assertRaises(ValueError,self.go,'评估',scores=[30]*6,due='2025-01-01')
        d=app.snapshot(self.db)
        self.assertEqual((len(d['reviews']),len(d['events']),d['apps'][0]['status']),(0,2,'待评估'))

    def test_11_multiple_reviews(self):
        self.go('提交')
        for _ in range(2):
            self.go('评估',scores=[55]*6)
            self.go('整改')
        self.assertEqual(self.go('评估'),'待审批')
        d=app.snapshot(self.db)
        self.assertEqual(len(d['reviews']),3)
        self.assertEqual(len(d['issues']),2)
        self.assertTrue(all(i['reply'] and i['closed'] for i in d['issues']))

    def test_12_return(self):
        self.check_route('提交','评估','退回','整改','评估')
        self.assertEqual(self.go('批准'),'待备案')

    def test_13_filing(self):
        self.check_route('提交','评估','批准')
        self.assertEqual(self.go('备案',kind='办理中'),'办理中')
        self.assertRaises(ValueError,self.go,'上线')
        self.assertRaises(ValueError,self.go,'备案',kind='已备案',number=' ')
        self.go('备案',kind='已备案',number='A')
        self.assertEqual(self.go('上线'),'已上线')
        self.assertRaises(ValueError,self.go,'上线')

    def test_14_not_applicable(self):
        self.check_route('提交','评估','批准')
        self.assertRaises(ValueError,self.go,'备案',kind='不适用',material='')
        self.assertEqual(self.go('备案',kind='不适用'),'待上线')

    def test_15_unique_number(self):
        self.check_route('提交','评估','批准')
        self.go('备案',kind='已备案',number='B')
        self.go('登记',**dict(self.fields,version='2'))
        self.check_route('提交','评估','批准')
        self.assertRaises(sqlite3.IntegrityError,self.go,'备案',kind='已备案',number='B')

    def test_16_persistence(self):
        app.init()
        self.assertEqual(len(app.snapshot(self.db)['apps']),1)
        self.assertEqual(self.db.execute('PRAGMA integrity_check').fetchone()[0],'ok')


if __name__=='__main__':unittest.main()
