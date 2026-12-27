"""版本必测案例、复测对象和办理规则。只在调用方的数据库事务中操作。"""
import datetime as dt
import hashlib
import json

import agent_lab
import harness
from ledger_workflow import field, require, OWNER

MODES = ('辅助评估','关键必测','人工材料')


def digest(value):
    return hashlib.sha256(agent_lab.canonical(value).encode()).hexdigest()


def key(q):
    # 导入时的流水号不属于业务判据，真实题目内容及评分标准发生变化则独立计数。
    return digest(q.get('scenario',{k:v for k,v in q.items() if k!='id'}))


def target(source,profile,setup):
    return digest([source,profile and profile['system'],setup])[:20]


def environment(db,rid):
    source = json.loads(db.execute('SELECT source FROM lab_runs WHERE id=?',(rid,)).fetchone()[0])
    return target(source,harness.snapshot(db,rid),agent_lab.config(db,rid))


def mapped(db,aid,gen,ref):
    row = db.execute('SELECT candidate FROM release_targets WHERE app_id=? AND generation=? AND original=?',
                     (aid,gen,ref)).fetchone()
    return row[0] if row else ref


def verify_target(db,user,data,aid,gen,original,candidate,now):
    if not aid:
        return
    expected = mapped(db,aid,gen,original)
    if candidate==expected:
        return
    require(expected==original,'本次构建已确认其他测试环境，请核对或登记新构建')
    require(gen and user['role']==OWNER and data.get('confirmTarget') is True,
            '测试环境或指令已改变。请由应用负责人登记新构建并确认对应关系，实验请使用独立任务')
    db.execute('INSERT INTO release_targets VALUES(?,?,?,?,?,?,?)',
               (aid,gen,original,candidate,user['name'],field(data,'targetNote'),now))


def reset(db,item):
    db.execute("""INSERT INTO quality_rounds VALUES(?,1,(SELECT coalesce(max(id),0) FROM lab_runs))
                  ON CONFLICT(item) DO UPDATE SET cycle=cycle+1,after_run=excluded.after_run""",(item,))


def fresh(db,item,rid):
    row = db.execute('SELECT after_run FROM quality_rounds WHERE item=?',(item,)).fetchone()
    return not row or rid>row[0]


def add(db,aid,rid,seq,origin,note,now,env=None):
    q = db.execute('SELECT question FROM lab_cases WHERE run_id=? AND seq=?',(rid,seq)).fetchone()
    require(q,'原案例不存在')
    fp = (env or environment(db,rid))+':'+key(json.loads(q[0]))
    db.execute("""INSERT INTO release_cases(app_id,fingerprint,run_id,seq,origin,note,created)
                  VALUES(?,?,?,?,?,?,?) ON CONFLICT(app_id,fingerprint) DO NOTHING""",
               (aid,fp,rid,seq,origin,note,now))


def import_run(db,aid,rid,origin,note,now,seq=None):
    env = environment(db,rid)
    seqs = db.execute('SELECT seq FROM lab_cases WHERE run_id=? AND (? IS NULL OR seq=?)',(rid,seq,seq)).fetchall()
    require(seqs,'请选择有效案例')
    for row in seqs:
        add(db,aid,rid,row[0],origin,note,now,env)


def capture(db,aid,source,now):
    origin = '变更回归' if aid==source else '继承版本'
    if aid!=source:
        db.execute("""INSERT OR IGNORE INTO release_cases(app_id,fingerprint,run_id,seq,origin,note,created)
                      SELECT ?,fingerprint,run_id,seq,?,note,? FROM release_cases WHERE app_id=?""",
                   (aid,origin,now,source))
    for r in db.execute("""SELECT id FROM lab_runs WHERE app_id=? AND status='已完成'
            AND json_extract(source,'$.kind')!='demo' AND plan!='同题'
            AND id NOT IN (SELECT run_id FROM release_comparisons) ORDER BY id""",(source,)):
        import_run(db,aid,r[0],origin,'来源版本 #'+str(source),now)


def rule(db,app):
    row = db.execute('SELECT mode,previous FROM release_rules WHERE app_id=?',(app['id'],)).fetchone()
    return dict(row) if row else dict(mode='辅助评估',previous=None)


def configure(db,aid,data,now):
    mode = data.get('mode','辅助评估')
    require(mode in MODES,'请选择办理方式')
    prev = data.get('previous') or None
    if prev is not None:
        require(type(prev) is int and db.execute("""SELECT 1 FROM apps a JOIN apps b
                ON a.name=b.name AND a.department=b.department WHERE a.id=? AND b.id=? AND b.id<a.id
                AND b.status!='草稿'""",(aid,prev)).fetchone(),'请选择同名同部门的已有版本')
    db.execute('INSERT INTO release_rules VALUES(?,?,?) ON CONFLICT(app_id) DO UPDATE SET mode=excluded.mode,previous=excluded.previous',
               (aid,mode,prev))
    if prev:
        capture(db,aid,prev,now)


def progress(db,app,gen,runs,assessed,problems,reasons):
    from quality import cases, diagnose, passed
    aid = app['id']
    policy = rule(db,app)
    older = [dict(v) for v in db.execute("""SELECT a.id,a.version,count(i.id) AS high FROM apps a
        LEFT JOIN quality_items i ON i.app_id=a.id AND i.severity='高' AND i.state NOT IN ('已关闭','已排除')
        WHERE a.name=? AND a.department=? AND a.id<? AND a.status!='草稿' GROUP BY a.id ORDER BY a.id DESC""",
        (app['name'],app['department'],aid))]
    if not policy['previous'] and any(o['high'] for o in older):
        reasons.append('同名历史版本有未结高风险，请在必测清单中选择来源版本并回归')
    seen = {}
    bindings = [dict(t) for t in db.execute('SELECT * FROM release_targets WHERE app_id=? AND generation=?',(aid,gen))]
    targets = {t['original']:t['candidate'] for t in bindings}
    for r in runs:
        rid = r['id']
        r['target'] = environment(db,rid)
        r['cited'] = bool(assessed and r['archived']==assessed['id'])
        if not r['current'] or r['status']!='已完成':
            continue
        for c in cases(db,rid):
            fp = r['target']+':'+key(c['q'])
            legacy = c['trace'] and 'critical' not in c['trace']
            state = '需新版核验' if legacy else '待复核' if c['pending'] else '通过' if passed(c) and not diagnose(c) else '未通过'
            if fp not in seen or (seen[fp][0]==rid and state!='通过'):
                seen[fp]=(rid,state)
    plan = []
    for t in db.execute("""SELECT p.*,c.question,r.plan,r.app_id AS sourceApp,
                    json_extract(r.source,'$.kind') AS kind,json_extract(r.source,'$.name') AS model
                    FROM release_cases p JOIN lab_cases c USING(run_id,seq) JOIN lab_runs r ON r.id=p.run_id
                    WHERE p.app_id=? ORDER BY p.id""",(aid,)):
        base,k = t['fingerprint'].split(':')
        env = targets.get(base,base)
        rid,state = seen.get(env+':'+k,(None,'未测'))
        q = json.loads(t['question'])
        plan.append(dict(id=t['id'],run=t['run_id'],seq=t['seq'],origin=t['origin'],note=t['note'],
                         sourceApp=t['sourceApp'],title=q['prompt'][:100],model=t['model'],kind=t['kind'],
                         target=env,case=k[:12],latest=rid,state=state))
    missing = sum(p['state']!='通过' for p in plan)
    if missing:
        reasons.append(f'{missing} 项必测案例尚未通过，请按原判据和对应环境回归')
    if policy['mode']=='关键必测' and not plan:
        reasons.append('请先建立必测清单并完成实测')
    outstanding = [i['id'] for i in problems if i['state'] not in ('已关闭','已排除') and i['severity']!='高']
    if policy['mode']=='关键必测' and outstanding:
        reasons.append('关键必测模式下所有问题均须验收')
    waiver = None
    if assessed:
        w = db.execute('SELECT * FROM release_waivers WHERE review_id=?',(assessed['id'],)).fetchone()
        if w:
            waiver = dict(w,items=json.loads(w['items']))
    if app['status'] in ('待审批','待备案','办理中','待上线') and outstanding:
        if not waiver or not set(outstanding)<=set(waiver['items']) or waiver['until_day']<dt.date.today().isoformat():
            reasons.append('一般问题缺少有效例外，请退回重新评估')
    action = db.execute('SELECT reason,due,reply FROM issues WHERE app_id=? AND closed IS NULL',(aid,)).fetchone()
    return dict(policy=policy,previousOptions=older,plan=plan,missing=missing,uniqueCases=len(seen),
                mappings=bindings,waiver=waiver,ordinary=outstanding,returnInfo=dict(action) if action else None)


def assess(db,summary,data,ids,review_id,now):
    required = {p['latest'] for p in summary['plan']}
    cited = {r['id'] for r in summary['runs'] if r['archived'] and r['current']}
    require(required<=set(ids)|cited,'请引用所有必测项的最新通过报告')
    if summary['coverage'] and summary['policy']['mode']!='人工材料':
        require(ids or cited,'已有实测，请引用当前构建的评测报告')
    if summary['ordinary']:
        owner,why = field(data,'exceptionOwner',60),field(data,'exceptionReason')
        expiry = field(data,'exceptionUntil',10)
        require(dt.date.fromisoformat(expiry).isoformat()==expiry and expiry>=now[:10],'例外期限无效')
        db.execute('INSERT INTO release_waivers VALUES(?,?,?,?,?)',
                   (review_id,owner,expiry,why,json.dumps(summary['ordinary'])))
