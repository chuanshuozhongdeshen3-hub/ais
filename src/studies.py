"""多组同题实验。计划在创建事务内一次冻结，统计在查看时从当前复核分重新计算。"""
import hashlib
import json
from statistics import fmean, pstdev

import harness
import model_api
from ledger_workflow import require

KINDS = ('自动消融','交叉评测','版本回归','稳定性分析')


def name(h):
    return f"{h['name']} · v{h['revision']}" if h else '原生模型'


def scenarios(db, opts, target):
    kind = opts['kind']
    require(target or kind=='稳定性分析','请先选择 Harness 配置')
    if kind=='稳定性分析':
        return [(name(target),target)]
    if kind=='版本回归':
        prev = harness.version(db,opts.get('previous'),starting=True)
        require(prev['id']==target['id'] and prev['revision']<target['revision'],'请选择同一配置的更早版本')
        return [(name(prev),prev),(name(target),target)]
    if kind=='交叉评测':
        refs = opts.get('profiles',[])
        require(isinstance(refs,list) and len(refs)<=7,'交叉评测最多包含 8 个配置版本')
        profiles = [target]+[harness.version(db,v,starting=True) for v in refs]
        require(len({(v['id'],v['revision']) for v in profiles})==len(profiles),'请勿重复选择同一配置版本')
        return [('原生模型',None)]+[(name(h),h) for h in profiles]

    # 系统提示词独立成分，Skill 各自独立。只有一个组件时移除组即为原生组。
    parts = ([(0,'系统提示词')] if target['prompt'] else []) + [
        (i,'Skill · '+s['name']) for i,s in enumerate(target['skills'],1)]
    groups = [('完整 · '+name(target),target)]
    for idx,title in parts:
        label = '移除'+title
        if len(parts)==1:
            groups.append((label+'（原生）',None))
            continue
        prompt,skills,system = harness.instructions(dict(prompt=target['prompt'] if idx else '',
            skills=[v for i,v in enumerate(target['skills'],1) if i!=idx]))
        groups.append((label,dict(target,prompt=prompt,skills=skills,system=system,removed=title)))
    if len(parts)>1:
        groups.append(('原生模型',None))
    return groups


def create(db,data,target,source,judge,keys,configure,insert):
    opts = data['study']
    require(isinstance(opts,dict) and opts.get('kind') in KINDS,'实验类型无效')
    require(not data.get('paired') and data.get('app') is None,'多组实验请使用独立评测，勿同时选择双组对照')
    kind = opts['kind']
    repeats = opts.get('repeats',1)
    require(type(repeats) is int and 1<=repeats<=10,'重复轮数应为 1～10 的整数')
    require(kind!='稳定性分析' or repeats>=2,'稳定性分析至少需要两轮')
    groups = scenarios(db,opts,target)
    extra = opts.get('models',[])
    require(isinstance(extra,list) and len(extra)<=5,'最多选择 6 个模型')
    require(not extra or kind=='交叉评测','仅交叉评测支持多模型')
    sources = [source]
    credentials = {0:keys}
    for i,raw in enumerate(extra,1):
        require(isinstance(raw,dict),'模型配置无效')
        require((raw.get('kind')=='demo')==(source['kind']=='demo'),'离线演示与实测不能混用')
        spec,_,_ = configure(db,{k:raw.get(k) for k in ('kind','model','name','url')})
        if spec['kind']=='demo':
            spec = dict(spec,name=f'离线样例 {i+1} · 模拟回答')
        require(spec!=judge,'被测模型不可兼任裁判')
        require(spec not in sources,'请勿重复添加相同的被测模型')
        sources.append(spec)
        credentials[i] = (model_api.key(raw.get('key',''),spec),keys[1])
    require(kind!='交叉评测' or len(sources)>1 or len(groups)>2,'请增加一个模型或另一个配置版本')
    require(len(groups)*len(sources)*repeats<=120,'单次实验最多 120 个任务，请减少轮数、模型或配置')
    first = None
    for rnd in range(1,repeats+1):
        for model_no,spec in enumerate(sources):
            for arm,(label,h) in enumerate(groups):
                rid = insert('等待中' if first else '运行中',None,None,spec)
                first = first or rid
                effective = None
                if h and 'removed' in h:
                    effective = json.dumps(h,ensure_ascii=False)
                elif h:
                    db.execute('INSERT INTO lab_bindings(run_id,harness,revision) VALUES(?,?,?)',
                               (rid,h['id'],h['revision']))
                db.execute("""INSERT INTO lab_trials(run_id,study,experiment,model_no,arm,round_no,label,effective)
                              VALUES(?,?,?,?,?,?,?,?)""",(rid,first,kind,model_no,arm,rnd,label,effective))
    return first,credentials


def resume(db,row,data):
    trial = db.execute('SELECT study FROM lab_trials WHERE run_id=?',(row['id'],)).fetchone()
    if not trial:
        return None
    given = data.get('modelKeys',{})
    require(isinstance(given,dict),'模型密钥格式错误')
    judge_key = model_api.key(data.get('judgeKey',''),json.loads(row['judge'] or 'null'))
    tasks = db.execute("""SELECT DISTINCT t.model_no,r.source FROM lab_trials t JOIN lab_runs r ON r.id=t.run_id
                          WHERE t.study=? AND r.status IN ('已暂停','等待中')""",(trial['study'],))
    return {i:(model_api.key(given.get(str(i),''),json.loads(raw)),judge_key) for i,raw in tasks}


def cancel_waiting(db):
    db.execute("""UPDATE lab_runs SET status='已终止', updated=datetime('now','localtime')
                  WHERE status='等待中' AND id IN (
                    SELECT run_id FROM lab_trials WHERE study IN (
                     SELECT t.study FROM lab_trials t JOIN lab_runs r ON r.id=t.run_id WHERE r.status='已终止'))""")


def next_run(db,rid):
    return db.execute("""SELECT t.run_id AS id FROM lab_trials t JOIN lab_runs r ON t.run_id=r.id
                         WHERE t.study=(SELECT study FROM lab_trials WHERE run_id=?)
                         AND r.status='等待中' ORDER BY t.run_id LIMIT 1""",(rid,)).fetchone()


def stats(values):
    if not values:
        return dict(mean=None,sd=None,low=None,high=None)
    return dict(mean=round(fmean(values),2),sd=round(pstdev(values),2) if len(values)>1 else None,
                low=round(min(values),2),high=round(max(values),2))


def weighted(rows,field):
    if not rows:
        return []
    total = sum(q['weight'] for q in rows)
    return [sum(q['weight']*q[field][i] for q in rows)/total for i in range(len(rows[0][field]))]


def summarize(rows):
    ready = [q for q in rows if q['valid']]
    values = weighted(ready,'scores')
    reference = weighted(ready,'reference')
    delta = [b-a for a,b in zip(reference,values)]
    return dict(total=len(rows),included=len(ready),**stats(values),
                rounds=[round(n,2) for n in values],referenceRounds=[round(n,2) for n in reference],
                baseline=stats(reference)['mean'],
                delta=stats(delta)['mean'],deltaSD=stats(delta)['sd'],
                down=sum(q['down']>0 for q in ready),up=sum(q['up']>0 for q in ready),
                alwaysDown=sum(q['down']==len(q['scores']) for q in ready),
                flips=sum(q['flip'] for q in ready),changed=sum(q['variants']>1 for q in rows))


def cell_data(questions,values,baseline):
    rows = []
    for i,q in enumerate(questions):
        scores = [v[i][0] for v in values]
        refs = [v[i][0] for v in baseline]
        valid = None not in scores and None not in refs
        delta = [b-a for a,b in zip(refs,scores)] if valid else []
        rows.append(dict(seq=i+1,weight=q.get('weight',1),dim=q['dim'],scores=scores,reference=refs,valid=valid,
            variants=len({v[i][1] for v in values}),delta=stats(delta)['mean'],
            passes=sum(n>=80 for n in scores) if valid else None,
            down=sum(a>=80>b for a,b in zip(refs,scores)) if valid else 0,
            up=sum(a<80<=b for a,b in zip(refs,scores)) if valid else 0,
            flip=valid and min(scores)<80<=max(scores),**stats(scores if valid else [])))
    dims = dict.fromkeys(q['dim'] for q in questions)
    return dict(summary=summarize(rows),items=rows,
                dimensions={d:summarize([q for q in rows if q['dim']==d]) for d in dims})


def report(db,runs,study):
    require(type(study) is int,'实验编号无效')
    members = sorted((r for r in runs if r['study']==study),key=lambda r:r['id'])
    require(members,'未找到实验')
    if any(r['status']!='已完成' for r in members):
        return None
    # 仅保留回答摘要以统计逐字变化，原文按题读取。
    groups = {}
    frozen = None
    for r in members:
        cases = db.execute('SELECT question,score,pending,answer FROM lab_cases WHERE run_id=? ORDER BY seq',(r['id'],))
        texts,values = [],[]
        for text,score,pending,answer in cases:
            texts.append(text)
            values.append((None if pending else score,hashlib.sha256(answer.encode()).digest()))
        if frozen is None:
            frozen = texts
        require(texts==frozen,'实验题目或评分标准不一致')
        group = groups.setdefault((r['model_no'],r['arm']),dict(model=r['model_no'],arm=r['arm'],
                                  label=r['label'],runs=[],values=[]))
        group['values'].append(values)
        group['runs'].append(r['id'])
    questions = [json.loads(t) for t in frozen]
    rounds = len(groups[0,0]['runs'])
    for (m,_),group in groups.items():
        require(len(group['runs'])==rounds,'实验轮次不完整')
        group.update(cell_data(questions,group['values'],groups[m,0]['values']))
    shared = [i for i in range(len(questions)) if all(g['items'][i]['valid'] for g in groups.values())]
    for group in groups.values():
        group['common'] = summarize([group['items'][i] for i in shared])
        del group['values']
    profiles = [harness.snapshot(db,g['runs'][0]) for g in groups.values() if g['model']==0]
    changes = version_changes(*profiles) if members[0]['experiment']=='版本回归' else []
    return dict(questions=questions,rounds=rounds,cells=list(groups.values()),profiles=profiles,changes=changes)


def version_changes(before,after):
    changes = []
    if before['prompt']!=after['prompt']:
        changes.append('系统提示词已修改')
    a,b = [{s['name']:s['content'] for s in h['skills']} for h in (before,after)]
    for key in a:
        if key not in b:
            changes.append('移除 Skill · '+key)
        elif b[key]!=a[key]:
            changes.append('修改 Skill · '+key)
    changes.extend('新增 Skill · '+k for k in b if k not in a)
    if [k for k in a if k in b]!=[k for k in b if k in a]:
        changes.append('已有 Skill 顺序调整')
    return changes or ['两版的实际系统指令相同']


def evidence(db,study,ids,seq):
    require(type(study) is int and type(seq) is int and seq>0 and isinstance(ids,list)
            and 1<=len(ids)<=20 and all(type(i) is int for i in ids),'题目编号无效')
    rows = []
    for rid in ids:
        row = db.execute("""SELECT c.* FROM lab_cases c JOIN lab_trials t ON c.run_id=t.run_id
                            WHERE t.study=? AND t.run_id=? AND c.seq=?""",(study,rid,seq)).fetchone()
        require(row,'题目与实验不匹配')
        checks = db.execute('SELECT * FROM lab_checks WHERE run_id=? AND seq=? ORDER BY id',(rid,seq))
        rows.append(dict(row,question=json.loads(row['question']),checks=[dict(c) for c in checks]))
    return dict(rows=rows)
