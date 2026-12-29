"""SQLite 连接与兼容升级。路径由启动入口或测试调用者显式指定。"""
from contextlib import closing
from pathlib import Path
import sqlite3

import datetime as dt
import quality
import accounts
import demo
from ledger_workflow import ROLES

SCHEMA = Path(__file__).with_name('schema.sql')


def connect(path):
    db = sqlite3.connect(path, timeout=8)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    return db


def init(path, *, empty=False, provision=True):
    """将建表、旧库升级、账号与可选样例放入一次初始化事务。"""
    with closing(connect(path)) as db, db:
        db.executescript('BEGIN IMMEDIATE;\n' + SCHEMA.read_text(encoding='utf-8'))
        columns = {row['name'] for row in db.execute('PRAGMA table_info(events)')}
        if 'actor' not in columns:
            db.execute('ALTER TABLE events ADD COLUMN actor TEXT REFERENCES accounts(name)')
        # 空值保留旧任务的判分与复核行为，不回算已有记录。
        for table, name, kind in [('apps','needs_test','INTEGER NOT NULL DEFAULT 0'),
                                  ('lab_cases','failure','TEXT'),('lab_cases','request_info','TEXT'),
                                  ('lab_runs','policy','TEXT'),('lab_cases','confidence','REAL'),
                                  ('lab_cases','review_flags','TEXT')]:
            if name not in {col['name'] for col in db.execute(f'PRAGMA table_info({table})')}:
                db.execute(f'ALTER TABLE {table} ADD COLUMN {name} {kind}')
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='quality_migrations'").fetchone():
            quality.migrate(db,dt.datetime.now().isoformat(' ',timespec='seconds'))
        if provision:
            accounts.init_users(db, ROLES)
        if not empty and not db.execute('SELECT 1 FROM apps').fetchone():
            demo.seed(db)
