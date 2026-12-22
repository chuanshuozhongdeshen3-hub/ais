"""第二版的登录、材料与兼容性回归测试。"""
import base64
import sqlite3
import tempfile
import unittest
from pathlib import Path

import accounts
import app


class Extensions(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(setattr,app,'DB',app.DB)
        app.DB=Path(tmp.name)/'test.sqlite'
        app.init(empty=True,provision=False)
        self.db=app.connect()
        self.addCleanup(self.db.close)
        if self._testMethodName.startswith('test_account'):
            accounts.init_users(self.db,app.ROLES[:1])
            self.db.commit()

    def test_account_login(self):
        token=accounts.login(self.db,'owner','owner-demo-26')
        self.assertEqual(accounts.current(self.db,token),{'name':'owner','role':app.OWNER})
        accounts.logout(self.db,token)
        self.assertIsNone(accounts.current(self.db,token))

    def test_account_password(self):
        token=accounts.login(self.db,'owner','owner-demo-26')
        accounts.change_password(self.db,'owner','owner-demo-26','new-example-2026')
        self.assertIsNone(accounts.current(self.db,token))
        self.assertTrue(accounts.verify(self.db,'owner','new-example-2026'))

    def test_account_expiry(self):
        token=accounts.login(self.db,'owner','owner-demo-26')
        self.db.execute('UPDATE sessions SET expires=0')
        self.assertIsNone(accounts.current(self.db,token))

    def test_account_snapshot(self):
        view=app.snapshot(self.db)
        self.assertNotIn('accounts',view)
        self.assertNotIn('sessions',view)

    def create_review(self,attachment):
        with self.db:
            aid=app.change(self.db,dict(action='登记',role=app.OWNER,name='演示',version='1',
                           owner='甲',department='A',model='M',scenario='归档'))
            app.change(self.db,dict(id=aid,revision=1,role=app.OWNER,action='提交'))
        with self.db:
            app.change(self.db,dict(id=aid,revision=2,role=app.EXPERT,action='评估',
                       scores=[90]*6,veto=False,note='材料确认',attachment=attachment))

    def test_file_store(self):
        body=b'%PDF-1.4 test'
        self.create_review(dict(name='材料.pdf',body=base64.b64encode(body).decode()))
        self.assertEqual(app.snapshot(self.db)['materials'],[dict(event_id=3,name='材料.pdf',size=len(body))])
        self.assertEqual(self.db.execute('SELECT body FROM materials').fetchone()[0],body)

    def test_file_rollback(self):
        with self.assertRaises(ValueError):
            self.create_review(dict(name='材料.png',body='YWJj'))
        view=app.snapshot(self.db)
        self.assertEqual([len(view[k]) for k in ('reviews','events','materials')],[0,2,0])
        self.assertEqual(view['apps'][0]['status'],'待评估')

    def test_file_limit(self):
        with self.assertRaises(ValueError):
            self.create_review(dict(name='材料.pdf',body=base64.b64encode(b'%PDF-'+bytes(5242880)).decode()))
        self.assertEqual(app.snapshot(self.db)['materials'],[])

    def test_legacy(self):
        # 在独立文件内创建与第一版相同的业务表和一条旧记录。
        app.DB=app.DB.with_name('old.sqlite')
        with sqlite3.connect(app.DB) as legacy:
            legacy.executescript("""
                CREATE TABLE events(id INTEGER PRIMARY KEY,app_id INTEGER NOT NULL,
                  role TEXT,action TEXT,note TEXT,target TEXT,created TEXT);
                CREATE TABLE apps(id INTEGER PRIMARY KEY,name TEXT,version TEXT,
                  department TEXT,owner TEXT,model TEXT,scenario TEXT,status TEXT,
                  updated TEXT,revision INTEGER);
                INSERT INTO apps VALUES(1,'旧版本','1','A','B','C','D','草稿','2026-12-01',1);
                INSERT INTO events VALUES(1,1,'应用负责人','登记','旧版本','草稿','2026-12-01');
            """)
        legacy.close()
        app.init(provision=False)
        app.init(provision=False)
        db=app.connect()
        self.addCleanup(db.close)
        data=app.snapshot(db)
        self.assertEqual(len(data['apps']),1)
        self.assertEqual(data['events'][0]['note'],'旧版本')
        self.assertIsNone(data['events'][0]['actor'])

