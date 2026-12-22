"""单机版生成式 AI 应用安全评估与备案台账。仅依赖 Python 标准库。"""
import argparse
import datetime as dt
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sqlite3
import sys
from urllib.parse import quote
import webbrowser

import accounts
import storage
from scoring import DIMENSIONS, WEIGHTS, PASS_SCORE, is_passed
from ledger_workflow import ROLES, RULES, change, require

ASSETS = Path(__file__).resolve().parent
HOME = Path(sys.executable).parent if getattr(sys, 'frozen', False) else ASSETS
DB = HOME / 'ledger.sqlite'


def snapshot(db):
    data={t:[dict(r) for r in db.execute('SELECT * FROM '+t+' ORDER BY rowid DESC')]
          for t in ('apps','reviews','issues','filings','events')}
    for review in data['reviews']:
        review['passed'] = is_passed(review['score'], review['veto'])
    data['materials']=[dict(r) for r in db.execute(
        'SELECT event_id,name,length(body) AS size FROM materials ORDER BY event_id DESC')]
    return dict(data,roles=ROLES,rules=RULES,weights=WEIGHTS,dims=DIMENSIONS,passScore=PASS_SCORE,
                today=dt.date.today().isoformat())


class Handler(BaseHTTPRequestHandler):
    def reply(self,body,code=200,kind='application/json',headers=None):
        if not isinstance(body,bytes):
            body=json.dumps(body,ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type',kind+('; charset=utf-8' if kind!='application/octet-stream' else ''))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Length',str(len(body)))
        for key,value in (headers or {}).items():
            self.send_header(key,value)
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        return self.headers.get('Host') in [f'{h}:{self.server.server_port}' for h in ['127.0.0.1','localhost']]

    def session_token(self):
        cookies=SimpleCookie()
        try:
            cookies.load(self.headers.get('Cookie',''))
        except CookieError:
            return ''
        key='zh_'+str(self.server.server_port)
        return cookies[key].value if key in cookies else ''

    def session_headers(self,token):
        key='zh_'+str(self.server.server_port)
        return {'Set-Cookie':f'{key}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={accounts.MAX_AGE if token else 0}'}

    def do_GET(self):
        if not self.local():
            return self.reply({},403)
        static={'/':('index.html','text/html'),'/ledger.js':('ledger.js','text/javascript'),'/ui.js':('ui.js','text/javascript'),'/style.css':('style.css','text/css')}
        if self.path in static:
            fn,kind=static[self.path]
            return self.reply((ASSETS/fn).read_bytes(),kind=kind)
        download=re.fullmatch(r'/materials/([0-9]{1,15})',self.path)
        if not download and self.path!='/api':
            return self.reply({},404)
        db=storage.connect(DB)
        try:
            db.execute('BEGIN')
            user=accounts.current(db,self.session_token())
            if not user:
                return self.reply({'error':'请先登录'},401)
            if download:
                row=db.execute('SELECT name,body FROM materials WHERE event_id=?',(download[1],)).fetchone()
                if not row:
                    return self.reply({},404)
                disposition="attachment; filename*=UTF-8''"+quote(row['name'],safe='')
                return self.reply(row['body'],kind='application/octet-stream',
                                  headers={'Content-Disposition':disposition})
            self.reply(dict(snapshot(db),user=user))
        finally:
            db.close()

    def do_POST(self):
        if (not self.local() or self.path not in ['/api','/login','/logout','/password']
                or self.headers.get('Content-Type')!='application/json'
                or self.headers.get('Origin')!='http://'+self.headers.get('Host','')):
            return self.reply({},403)
        db=storage.connect(DB)
        try:
            size=int(self.headers.get('Content-Length',0))
            limit=7*1024*1024 if self.path=='/api' else 8192
            require(0<size<=limit,'请求过大或格式错误，请检查附件')
            data=json.loads(self.rfile.read(size))
            require(isinstance(data,dict),'请求格式错误')
            token=self.session_token()
            headers={}
            result={'ok':True}
            with db:
                db.execute('BEGIN IMMEDIATE')
                if self.path=='/login':
                    new=accounts.login(db,data.get('name'),data.get('password'),token)
                    headers=self.session_headers(new)
                elif self.path=='/logout':
                    accounts.logout(db,token)
                    headers=self.session_headers('')
                else:
                    user=accounts.current(db,token)
                    if not user:
                        return self.reply({'error':'请重新登录'},401)
                    require(data.get('operator')==user['name'],'当前账号已变更，请刷新后操作')
                    if self.path=='/password':
                        accounts.change_password(db,user['name'],data.get('old'),data.get('password'))
                        headers=self.session_headers('')
                    else:
                        result={'id':change(db,dict(data,role=user['role']),actor=user['name'])}
            self.reply(result,headers=headers)
        except sqlite3.IntegrityError:
            self.reply({'error':'应用名称与版本组合或备案编号已存在'},409)
        except (ValueError,TypeError,sqlite3.ProgrammingError,OverflowError,RecursionError) as e:
            self.reply({'error':str(e) if type(e) is ValueError else '输入格式错误'},400)
        except sqlite3.OperationalError:
            self.reply({'error':'数据库暂不可写，请检查目录权限并重试'},503)
        finally:
            db.close()


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--port',type=int,default=8765)
    ap.add_argument('--no-browser',action='store_true')
    ap.add_argument('--empty',action='store_true',help='首次运行不载入演示数据')
    args=ap.parse_args()
    storage.init(DB, empty=args.empty)
    try: server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    except OSError: server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    url=f'http://127.0.0.1:{server.server_port}/'
    print('AI Ledger |',url,'| Ctrl+C to stop',flush=True)
    if not args.no_browser: webbrowser.open(url)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()

