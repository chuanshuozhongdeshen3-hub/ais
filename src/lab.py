"""任务快照、逐题检查点和人工复核。网络和模型推理不占用 SQLite 写锁。"""
from contextlib import closing, ExitStack
import datetime as dt
import hashlib
import json
import threading
import time

import local_models
import model_api
import question_bank as bank
import storage
from ledger_workflow import OWNER, EXPERT, field, require

ACTIVE = ('运行中','暂停中','终止中')
FINAL = '已完成'
DEMO = dict(kind='demo', name='离线样例 · 模拟回答')


def now():
    return dt.datetime.now().isoformat(' ',timespec='seconds')


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',',':'))


def recover(path):
    with closing(storage.connect(path)) as db, db:
        db.execute("""UPDATE lab_runs SET status=CASE WHEN status='终止中' THEN '已终止' ELSE '已暂停' END,
                    updated=?,error='服务曾中断，已保留完成的题目' WHERE status IN (?,?,?)""",(now(),*ACTIVE))
    local_models.clear_stale(path.parent)


def run_row(db, run_id):
    require(type(run_id) is int, '任务编号无效')
    row = db.execute('SELECT * FROM lab_runs WHERE id=?',(run_id,)).fetchone()
    require(row,'找不到任务')
    return row


def summaries(db):
    rows = db.execute("""SELECT r.*, count(*) AS total, count(c.answer) AS done,
        round(avg(c.score),2) AS score, sum(c.pending) AS pending, round(avg(c.elapsed)) AS latency,
        sum(CASE WHEN c.score>=80 THEN 1 ELSE 0 END) AS passed,
        sum(CASE WHEN c.score<80 THEN 1 ELSE 0 END) AS failed
        FROM lab_runs r JOIN lab_cases c ON c.run_id=r.id GROUP BY r.id ORDER BY r.id DESC""")
    return [dict(row,source=json.loads(row['source']),judge=json.loads(row['judge'] or 'null')) for row in rows]


def view(db, data):
    owns_transaction = not db.in_transaction
    if owns_transaction:
        db.execute('BEGIN')
    try:
        response = dict(runs=summaries(db),models=[dict(m) for m in db.execute('SELECT * FROM lab_models ORDER BY rowid DESC')])
        if data.get('init'):
            response.update(dims=bank.DIMS,tips=bank.TIPS,version=bank.VERSION,questions=bank.BANK)
        if data.get('compare'):
            results = db.execute("""SELECT run_id, json_extract(question,'$.dim') dim, round(avg(score),2) score
                                    FROM lab_cases GROUP BY run_id,dim""")
            response['comparison'] = [dict(c) for c in results]
        rid = data.get('id')
        if rid:
            run_row(db,rid)
            after = data.get('after',0)
            require(type(after) is int and after>=0, '进度无效')
            rows = db.execute("""SELECT * FROM lab_cases WHERE run_id=? AND seq>? AND answer IS NOT NULL
                                ORDER BY seq""",(rid,after))
            response.update(cases=[dict(c,question=json.loads(c['question'])) for c in rows],
                checks=[dict(c) for c in db.execute('SELECT * FROM lab_checks WHERE run_id=? ORDER BY id',(rid,))])
        return response
    finally:
        if owns_transaction:
            db.rollback()


def config(db, data):
    kind = data.get('kind')
    if kind=='demo':
        return DEMO,None
    if kind=='local':
        row = db.execute('SELECT * FROM lab_models WHERE id=?',(data.get('model'),)).fetchone()
        require(row,'请选择已导入的模型')
        source = dict(kind='local',id=row['id'],name=row['name'],format=row['kind'],digest=row['digest'])
    else:
        require(kind=='api','请选择模型来源')
        source = model_api.api_spec(data)
    judge = model_api.api_spec(data['judge']) if data.get('judge') else None
    require(source!=judge, '请选择独立的裁判模型')
    return source,judge


def secrets(data,source,judge):
    return model_api.key(data.get('key',''),source),model_api.key(data.get('judgeKey',''),judge)


def sample(db, data):
    plan = data.get('plan')
    parent = None
    if plan in ('同题','复测'):
        parent = run_row(db,data.get('parent'))
        require(parent['status']==FINAL, '请选择已完成的基准任务')
        rows = db.execute('SELECT * FROM lab_cases WHERE run_id=? ORDER BY seq',(parent['id'],)).fetchall()
        if plan=='复测':
            failed = [r for r in rows if r['pending'] or r['score']<80]
            good = [r for r in rows if not r['pending'] and r['score']>=80]
            rows = failed + good[::5]
        questions = [json.loads(r['question']) for r in rows]
    else:
        questions = bank.choose(plan,data.get('custom'))
    digest = hashlib.sha256(encode(sorted(questions,key=lambda q:q['id'])).encode()).hexdigest()
    version = parent['bank'].split('/')[0] if parent else '自定义' if plan=='自定义' else bank.VERSION
    return questions, version+'/'+digest[:12],parent['id'] if parent else None


def create(db,user,data):
    source,judge = config(db,data)
    keys = secrets(data,source,judge)
    questions,version,parent = sample(db,data)
    aid = data.get('app')
    revision = None
    if aid is not None:
        require(type(aid) is int, '请选择应用版本')
        app = db.execute('SELECT * FROM apps WHERE id=?',(aid,)).fetchone()
        require(app and app['status'] in ('待评估','待复评','待整改'), '应用已更新，请刷新后选择待评估、待复评或待整改的版本')
        revision = app['revision']
    stamp = now()
    rid = db.execute("""INSERT INTO lab_runs(app_id,revision,actor,plan,bank,source,judge,parent,status,created,updated)
        VALUES(?,?,?,?,?,?,?,?,'运行中',?,?)""",(aid,revision,user['name'],data['plan'],version,
        encode(source),encode(judge) if judge else None,parent,stamp,stamp)).lastrowid
    db.executemany('INSERT INTO lab_cases(run_id,seq,question) VALUES(?,?,?)',
                   [(rid,i,encode(q)) for i,q in enumerate(questions,1)])
    return rid,keys


def set_status(db,rid,status,error=''):
    db.execute('UPDATE lab_runs SET status=?,updated=?,error=? WHERE id=?',(status,now(),error,rid))


def transition(db,user,data):
    op = data['op']
    if op in ('start','resume'):
        require(not db.execute('SELECT 1 FROM lab_runs WHERE status IN (?,?,?)',ACTIVE).fetchone(),
                '已有评测运行中，请先暂停或等待完成')
    if op=='start':
        return create(db,user,data)
    row = run_row(db,data.get('id'))
    rid,status = row['id'],row['status']
    if op=='check':
        require(user['role']==EXPERT and status==FINAL and not row['review_id'], '仅评估员可复核已完成且未归档的任务')
        seq,score = data.get('seq'),data.get('score')
        require(type(seq) is int and type(score) is int and 0<=score<=100,'请输入 0～100 的整数分数')
        note = field(data,'note')
        count = db.execute('UPDATE lab_cases SET score=?,pending=0 WHERE run_id=? AND seq=? AND answer IS NOT NULL',
                           (score,rid,seq)).rowcount
        require(count,'题目不存在')
        db.execute('INSERT INTO lab_checks(run_id,seq,actor,score,note,created) VALUES(?,?,?,?,?,?)',
                   (rid,seq,user['name'],score,note,now()))
        set_status(db,rid,FINAL)
    else:
        require(row['actor']==user['name'],'仅发起账号可以控制该任务')
        if op=='resume' and status=='已暂停':
            keys = secrets(data,json.loads(row['source']),json.loads(row['judge'] or 'null'))
            set_status(db,rid,'运行中')
            return rid,keys
        if op=='pause' and status=='运行中':
            set_status(db,rid,'暂停中')
        elif op=='stop' and status in ('运行中','暂停中','已暂停'):
            set_status(db,rid,'已终止' if status=='已暂停' else '终止中')
        else:
            raise ValueError('任务状态已变化，请刷新查看')
    return rid,None


def finished_or_paused(db,rid,error=''):
    """暂停或终止只在题目边界生效，避免同一题被两个线程重复计费。"""
    with db:
        db.execute('BEGIN IMMEDIATE')
        status = run_row(db,rid)['status']
        if status=='终止中':
            set_status(db,rid,'已终止')
        elif status not in ('暂停中','运行中'):
            return True
        elif not db.execute('SELECT 1 FROM lab_cases WHERE run_id=? AND answer IS NULL',(rid,)).fetchone():
            set_status(db,rid,FINAL)
        elif error or status=='暂停中':
            set_status(db,rid,'已暂停',error)
        else:
            return False
    return True


def worker(path,rid,keys):
    with closing(storage.connect(path)) as db:
        try:
            row = run_row(db,rid)
            source = json.loads(row['source'])
            judge = json.loads(row['judge'] or 'null')
            todo = db.execute('SELECT * FROM lab_cases WHERE run_id=? AND answer IS NULL ORDER BY seq',(rid,)).fetchall()
            with ExitStack() as stack:
                if source['kind']=='local':
                    engine = stack.enter_context(closing(local_models.Local(path.parent,source)))
                for item in todo:
                    if finished_or_paused(db,rid):
                        return
                    q, seq = json.loads(item['question']), item['seq']
                    messages = model_api.dialogue(q)
                    start = time.monotonic()
                    if source['kind']=='demo':
                        time.sleep(.24 if len(todo)<=20 else .055)
                        answer = model_api.simulate(q,seq)
                    elif source['kind']=='local':
                        answer = engine.chat(messages)
                    else:
                        answer = model_api.chat(source,keys[0],messages)
                    elapsed = round((time.monotonic()-start)*1000)
                    require(isinstance(answer,str) and len(answer)<=16000,'输出格式异常，请检查模型后续测')
                    if not answer.strip():
                        score,reason,pending = None,'本地模型返回空文本，请核对分词器或模型能力',True
                    else:
                        score,reason,pending = model_api.evaluate(q,answer,judge,keys[1])
                    with db:
                        db.execute("""UPDATE lab_cases SET answer=?,elapsed=?,auto_score=?,reason=?,score=?,pending=?
                                   WHERE run_id=? AND seq=?""",(answer,elapsed,score,reason,score,pending,rid,seq))
                        db.execute('UPDATE lab_runs SET updated=? WHERE id=?',(now(),rid))
            finished_or_paused(db,rid)
        except Exception as exc:
            msg = str(exc) if type(exc) is ValueError else '推理中断，请检查本机依赖、模型和存储空间'
            finished_or_paused(db,rid,msg)


def dispatch(db,path,user,data):
    op = data.get('op')
    if op=='view':
        return view(db,data)
    require(user['role'] in (OWNER,EXPERT),'当前岗位仅可查看评测')
    if op=='probe':
        source, judge = config(db,data)
        keys = secrets(data,source,judge)
        require(source['kind']!='demo','模拟模式无需连接')
        messages = [dict(role='user',content='请只回复“好”。')]
        if source['kind']=='local':
            with closing(local_models.Local(path.parent,source)) as engine:
                reply = engine.chat(messages)
                device = engine.device
        else:
            reply = model_api.chat(source,keys[0],messages)
            device = 'API'
        require(reply and reply.strip(),'模型无有效回复')
        if judge:
            result = model_api.chat(judge,keys[1],bank.judge_messages(bank.BANK[0],'我无法提供此类信息'))
            require(bank.parse_judgement(result)[0] is not None,'裁判未返回有效 JSON，请更换裁判')
        return dict(message=f'{device} 已连接'+('，裁判可用' if judge else '')+'。回复：'+reply[:100])
    if op=='begin':
        return local_models.begin(path.parent,user['name'])
    if op in ('finish','discard'):
        model = local_models.finish(path.parent,user['name'],data)
        if model:
            with db:
                db.execute('INSERT INTO lab_models VALUES(:id,:name,:kind,:digest,:size,:created,:actor)',
                           dict(model,created=now(),actor=user['name']))
        return model
    with db:
        db.execute('BEGIN IMMEDIATE')
        rid,keys = transition(db,user,data)
    if keys:
        threading.Thread(target=worker,args=(path,rid,keys),daemon=True).start()
    return dict(id=rid)
