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
import lab
import lab_export
import local_models
import storage
import quality
from scoring import DIMENSIONS, WEIGHTS, PASS_SCORE, is_passed
from ledger_workflow import ROLES, RULES, Forbidden, authorize, change, require

ASSETS = Path(__file__).resolve().parent
HOME = Path(sys.executable).parent if getattr(sys, 'frozen', False) else ASSETS
DB = HOME / 'ledger.sqlite'


def snapshot(db):
    data={t:[dict(r) for r in db.execute('SELECT * FROM '+t+' ORDER BY rowid DESC')]
          for t in ('apps','reviews','issues','filings','events')}
    linked=dict(db.execute('SELECT review_id,id FROM lab_runs WHERE review_id IS NOT NULL'))
    extra={}
    for link in db.execute('SELECT * FROM quality_evidence ORDER BY run_id'):
        extra.setdefault(link['review_id'],[]).append(link['run_id'])
    for a in data['apps']:
        a['release']=quality.release(db,a)
    for review in data['reviews']:
        review['passed'] = is_passed(review['score'], review['veto'])
        if review['id'] in linked:
            review['run'] = linked[review['id']]
            review['runs'] = [review['run'],*extra.get(review['id'],[])]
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
        static={'/':('index.html','text/html'),'/ledger.js':('ledger.js','text/javascript'),'/ui.js':('ui.js','text/javascript'),'/style.css':('style.css','text/css'),
                '/agent.js':('agent.js','text/javascript'),
                '/quality.js':('quality.js','text/javascript'),'/studies.js':('studies.js','text/javascript'),
                '/harness.js':('harness.js','text/javascript'),
                '/lab.js':('lab.js','text/javascript'),'/lab.css':('lab.css','text/css')}
        if self.path in static:
            fn,kind=static[self.path]
            return self.reply((ASSETS/fn).read_bytes(),kind=kind)
        download=re.fullmatch(r'/materials/([0-9]{1,15})',self.path)
        report=re.fullmatch(r'/reports/([0-9]{1,15})\.(docx|xlsx|pair\.xlsx|study\.xlsx)',self.path)
        if not download and not report and self.path!='/api':
            return self.reply({},404)
        db=storage.connect(DB)
        try:
            db.execute('BEGIN')
            user=accounts.current(db,self.session_token())
            if not user:
                return self.reply({'error':'请先登录'},401)
            if report:
                rid,ext=int(report[1]),report[2]
                try:
                    if user['role'] not in ROLES[:2]:
                        if ext in ('study.xlsx','pair.xlsx'):
                            raise Forbidden('当前岗位不能导出实验')
                        view=lab.report_view(db,user,rid)
                    elif ext=='study.xlsx':
                        view=lab.view(db,dict(studyId=rid))
                        require(view['analysis'],'实验还未完成')
                    elif ext=='pair.xlsx':
                        view=lab.view(db,dict(pair=rid))
                        require(view['experiment'],'对照实验还未完成')
                    else:
                        view=lab.view(db,dict(id=rid))
                    run=next(r for r in view['runs'] if r['id']==rid)
                except Forbidden as exc:
                    return self.reply({'error':str(exc)},403)
                except (ValueError,StopIteration):
                    return self.reply({},404)
                row=db.execute('SELECT name,version FROM apps WHERE id=?',(run['app_id'],)).fetchone()
                view['app']=' · '.join(row) if row else '独立评测'
                build=lab_export.word if ext=='docx' else lab_export.excel
                rows={'pair.xlsx':lab_export.pair_rows,'study.xlsx':lab_export.study_rows}.get(ext,lab_export.rows)
                return self.reply(build(rows(run,view)),kind='application/octet-stream',
                                  headers={'Content-Disposition':f'attachment; filename="ZhiHeng-{rid}.{ext}"'})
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
        upload=re.fullmatch(r'/upload/([a-f0-9]{32})/([a-zA-Z0-9_.-]{1,96})',self.path)
        if (not self.local() or (not upload and self.path not in ['/api','/login','/logout','/password','/lab'])
                or self.headers.get('Content-Type')!=('application/octet-stream' if upload else 'application/json')
                or self.headers.get('Origin')!='http://'+self.headers.get('Host','')):
            return self.reply({},403)
        db=storage.connect(DB)
        try:
            size=int(self.headers.get('Content-Length',0))
            if upload:
                user=accounts.current(db,self.session_token())
                if not user:
                    return self.reply({'error':'请重新登录'},401)
                authorize(user['role'], '评估')
                require(self.headers.get('X-Operator')==user['name'],'当前账号已变更，请刷新后操作')
                self.connection.settimeout(120)
                local_models.upload(DB.parent,user['name'],upload[1],upload[2],size,self.rfile)
                return self.reply({'ok':True})
            limit=7*1024*1024 if self.path in ('/api','/lab') else 8192
            require(0<size<=limit,'请求过大或格式错误，请检查附件')
            data=json.loads(self.rfile.read(size))
            require(isinstance(data,dict),'请求格式错误')
            token=self.session_token()
            if self.path=='/lab':
                user=accounts.current(db,token)
                if not user:
                    return self.reply({'error':'请重新登录'},401)
                require(data.get('operator')==user['name'],'当前账号已变更，请刷新后操作')
                return self.reply(lab.dispatch(db,DB,user,data))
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
        except Forbidden as exc:
            self.reply({'error':str(exc)},403)
        except sqlite3.IntegrityError:
            self.reply({'error':'应用名称与版本组合或备案编号已存在'},409)
        except (ValueError,TypeError,sqlite3.ProgrammingError,OverflowError,RecursionError) as e:
            self.reply({'error':str(e) if type(e) is ValueError else '输入格式错误'},400)
        except sqlite3.OperationalError:
            self.reply({'error':'数据库暂不可写，请检查目录权限并重试'},503)
        except OSError:
            self.reply({'error':'本机文件读写或推理进程启动失败，请检查可用空间及 Python 环境'},400)
        finally:
            db.close()


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--port',type=int,default=8765)
    ap.add_argument('--no-browser',action='store_true')
    ap.add_argument('--empty',action='store_true',help='首次运行不载入演示数据')
    args=ap.parse_args()
    # 避免再次打开单机程序时误将正在运行的任务标记为中断。
    if sys.platform=='win32':
        import msvcrt
        instance = DB.with_suffix('.sqlite.lock').open('a+b')
        try:
            msvcrt.locking(instance.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            instance.seek(1)
            existing = instance.read().decode('ascii',errors='ignore')
            if not args.no_browser and re.fullmatch(r'http://127\.0\.0\.1:\d{1,5}/',existing):
                webbrowser.open(existing)
            sys.exit('ZhiHeng is already running')
    storage.init(DB, empty=args.empty)
    lab.recover(DB)
    try: server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    except OSError: server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    url=f'http://127.0.0.1:{server.server_port}/'
    if sys.platform=='win32':
        instance.seek(1)
        instance.truncate()
        instance.write(url.encode('ascii'))
        instance.flush()
    print('AI Ledger |',url,'| Ctrl+C to stop',flush=True)
    if not args.no_browser: webbrowser.open(url)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()

