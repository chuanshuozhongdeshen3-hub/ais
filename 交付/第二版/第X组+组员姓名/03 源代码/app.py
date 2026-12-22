"""单机版生成式 AI 应用安全评估与备案台账。仅依赖 Python 标准库。"""
import argparse
from http.cookies import CookieError, SimpleCookie
from urllib.parse import quote
import re
import accounts
import materials
import datetime as dt
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sqlite3
import sys
import webbrowser

ASSETS = Path(__file__).resolve().parent
HOME = Path(sys.executable).parent if getattr(sys, 'frozen', False) else ASSETS
DB = HOME / 'ledger.sqlite'
OWNER, EXPERT, LEADER, CLERK = ROLES = ['应用负责人','安全评估员','审批负责人','备案专员']
WEIGHTS = [25,20,20,15,10,10]
DIMENSIONS = ['数据安全','内容安全','个人信息保护','模型管理','运行安全','管理制度']
RULES = {
 '登记':(OWNER,()), '修改':(OWNER,('草稿',)), '提交':(OWNER,('草稿',)),
 '评估':(EXPERT,('待评估','待复评')), '整改':(OWNER,('待整改',)),
 '批准':(LEADER,('待审批',)), '退回':(LEADER,('待审批',)),
 '备案':(CLERK,('待备案','办理中')), '上线':(OWNER,('待上线',))
}
FIELDS = ['name','version','department','owner','model','scenario']


def connect():
    db = sqlite3.connect(DB, timeout=8)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    return db


def require(ok, message):
    if not ok:
        raise ValueError(message)


def rating(scores, veto):
    require(isinstance(scores,list) and len(scores)==6 and all(
        type(x) is int and 0 <= x <= 100 for x in scores), '六项评分须为 0～100 的整数')
    require(type(veto) is bool, '请选择关键项结论')
    total = sum(x*w for x,w in zip(scores,WEIGHTS)) / 100
    level = '高风险' if veto or total<60 else '中风险' if total<80 else '较低风险' if total<90 else '低风险'
    return total, level, total>=80 and not veto


def change(db, data, now=None, *, actor=None):
    """调用方在事务中执行。版本号防止多页面重复提交。"""
    action, role = data.get('action'),data.get('role')
    require(action in RULES and role==RULES[action][0], '当前岗位不能执行这项操作')
    now = now or dt.datetime.now().isoformat(' ',timespec='seconds')
    def field(key, limit=500):
        x=data.get(key)
        require(isinstance(x,str) and 0<len(x.strip())<=limit and '\x00' not in x,
                f'请完整填写必填项，每项不超过 {limit} 字')
        return x.strip()
    if action!='登记':
        aid=data.get('id')
        row=db.execute('SELECT * FROM apps WHERE id=?',(aid,)).fetchone()
        require(row and row['revision']==data.get('revision'), '记录已更新或不存在，请刷新')
        require(row['status'] in RULES[action][1], '当前阶段不能执行此操作')
    if action in ('登记','修改'):
        values=[field(k,500 if k=='scenario' else 60) for k in FIELDS]
        status='草稿'
        if action=='登记':
            aid=db.execute('INSERT INTO apps(name,version,department,owner,model,scenario,status,updated) VALUES(?,?,?,?,?,?,?,?)',
                           (*values,status,now)).lastrowid
        else:
            db.execute('UPDATE apps SET name=?,version=?,department=?,owner=?,model=?,scenario=? WHERE id=?',(*values,aid))
        note=' · '.join(values[:2])
    elif action=='提交':
        status,note='待评估','提交本版本的应用资料'
    elif action=='评估':
        scores,veto=data.get('scores'),data.get('veto')
        score,level,passed=rating(scores,veto)
        note=field('note')
        db.execute('INSERT INTO reviews(app_id,scores,veto,score,level,note,created) VALUES(?,?,?,?,?,?,?)',
                   (aid,json.dumps(scores),veto,score,level,note,now))
        if row['status']=='待复评':
            db.execute('UPDATE issues SET closed=? WHERE app_id=? AND closed IS NULL',(now,aid))
        status='待审批' if passed else '待整改'
        note=f'{score:g} 分 · {level}'+(' · 关键项否决' if veto else '')+'｜'+note
    elif action=='整改':
        status,note='待复评',field('note')
        db.execute('UPDATE issues SET reply=? WHERE app_id=? AND closed IS NULL',(note,aid))
    elif action in ('批准','退回'):
        status,note=('待备案' if action=='批准' else '待整改'),field('note')
    elif action=='备案':
        kind=field('kind')
        require(kind in ['办理中','已备案','不适用'],'请指定办理结果')
        number=field('number',60) if kind=='已备案' else None
        material=field('material')
        db.execute('INSERT INTO filings VALUES(?,?,?,?,?) ON CONFLICT(app_id) DO UPDATE SET kind=excluded.kind, number=excluded.number,material=excluded.material,created=excluded.created',
                   (aid,kind,number,material,now))
        status='办理中' if kind=='办理中' else '待上线'
        note='｜'.join(filter(None,[kind,number,material]))
    else:
        status,note='已上线',field('note')
    if status=='待整改':
        due=field('due',10)
        require(len(due)==10 and dt.date.fromisoformat(due).isoformat()==due and due>=now[:10],'截止日期不能早于当日')
        db.execute('INSERT INTO issues(app_id,reason,due) VALUES(?,?,?)',(aid,note,due))
        note+='｜截至 '+due
    db.execute('UPDATE apps SET status=?,updated=?,revision=revision+1 WHERE id=?',(status,now,aid))
    event=db.execute('INSERT INTO events(app_id,role,action,note,target,created,actor) VALUES(?,?,?,?,?,?,?)',
                     (aid,role,action,note,status,now,actor))
    if 'attachment' in data:
        require(action in ('评估','整改','备案'),'当前操作不支持附件')
        materials.save(db,event.lastrowid,data['attachment'])
    return aid


def snapshot(db):
    data={t:[dict(r) for r in db.execute('SELECT * FROM '+t+' ORDER BY rowid DESC')]
          for t in ('apps','reviews','issues','filings','events')}
    data['materials']=[dict(r) for r in db.execute(
        'SELECT event_id,name,length(body) AS size FROM materials ORDER BY event_id DESC')]
    return dict(data,roles=ROLES,rules=RULES,weights=WEIGHTS,dims=DIMENSIONS,
                today=dt.date.today().isoformat())


def seed(db):
    samples=[
        ('客服对话助手','客户服务部','林岚','解答售后政策，转交人工复核','已上线',93),
        ('会议纪要生成器','综合办公室','陈晗','提取会议记录中的待办事项','待审批',86),
        ('营销文案工作台','品牌中心','陆川','制作活动宣传文案初稿','待整改',72),
        ('知识库问答','研发中心','程阳','按内部知识库回答产品问题','办理中',92),
        ('合同摘要助手','法务部','杨秋','汇总合同交付条款','待复评',78),
        ('产品说明书助手','研发中心','郭明','生成产品说明书初稿','待评估',0),
        ('工单智能分派','客户服务部','林岚','识别工单意图并建议分组','待上线',89),
        ('培训课件助手','培训部','孙牧','编写新员工培训提纲','待备案',91),
        ('招聘信息助手','人力资源部','许晴','根据岗位描述生成招募简介','待整改',55),
        ('经营月报助手','财务部','何鑫','汇总月度经营指标','草稿',0),
        ('多语种翻译台','品牌中心','陆川','生成产品介绍译文','待评估',0),
        ('制度检索助手','综合办公室','陈晗','根据制度原文提取办事流程','已上线',95)]
    for i,(name,dept,owner,scenario,target,s) in enumerate(samples):
        start=dt.datetime.now()-dt.timedelta(days=13-i)
        aid=None
        rev=0
        def step(action,**kwargs):
            nonlocal aid,rev
            aid=change(db,dict(id=aid,revision=rev,action=action,role=RULES[action][0],**kwargs),
                       (start+dt.timedelta(minutes=30*rev)).isoformat(' ',timespec='seconds'))
            rev+=1
        step('登记',name=name,version='v1.'+str(i%4),department=dept,owner=owner,
             scenario=scenario,model=['星河文本 2.0','青舟语言模型','云杉通用版'][i%3])
        if target=='草稿': continue
        step('提交')
        if target=='待评估': continue
        note={2:'补充宣传内容复核记录',4:'明确原件保存期限',8:'补齐个人信息授权记录'}.get(i,'已核对数据清单与人工复核记录')
        step('评估',scores=[s+4,s-4,s-1,s,s,s],veto=False,note=note,due=str(start.date()+dt.timedelta(days=7)))
        if target=='待整改': continue
        if target=='待复评':
            step('整改',note='已附保存期限说明，见材料 A-05')
            continue
        if target=='待审批': continue
        step('批准',note='同意进入备案核对环节')
        if target=='待备案': continue
        step('备案',kind='办理中' if target=='办理中' else '已备案',number=f'DEMO-{i+1:03}',material='材料目录 / 样例 '+str(i+1))
        if target=='已上线': step('上线',note='已完成上线核对，演示环境')


def init(empty=False, *, provision=True):
    db=connect()
    try:
        db.executescript((ASSETS/'schema.sql').read_text(encoding='utf8'))
        with db:
            db.execute('BEGIN IMMEDIATE')
            if not any(r['name']=='actor' for r in db.execute('PRAGMA table_info(events)')):
                db.execute('ALTER TABLE events ADD COLUMN actor TEXT REFERENCES accounts(name)')
            if provision:
                accounts.init_users(db,ROLES)
            if not empty and not db.execute('SELECT 1 FROM apps').fetchone():
                seed(db)
    finally:
        db.close()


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
        static={'/':('index.html','text/html'),'/ui.js':('ui.js','text/javascript'),'/style.css':('style.css','text/css')}
        if self.path in static:
            fn,kind=static[self.path]
            return self.reply((ASSETS/fn).read_bytes(),kind=kind)
        download=re.fullmatch(r'/materials/([0-9]{1,15})',self.path)
        if not download and self.path!='/api':
            return self.reply({},404)
        db=connect()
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
        db=connect()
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
    init(args.empty)
    try: server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    except OSError: server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    url=f'http://127.0.0.1:{server.server_port}/'
    print('AI Ledger |',url,'| Ctrl+C to stop',flush=True)
    if not args.no_browser: webbrowser.open(url)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()

