"""Harness 版本、纯文本指令组装和成对评测。只读取 Markdown 内容，不执行文件。"""
import json
from collections import Counter

from ledger_workflow import field, require


def catalog(db):
    rows = db.execute("""SELECT v.harness AS id,v.name,v.revision,v.actor,v.created,
                        h.archived,h.revision AS latest,length(v.system) AS size,
                        length(v.prompt) AS promptSize,json_array_length(v.skills) AS skillCount
                        FROM lab_harness_versions v JOIN lab_harnesses h ON h.id=v.harness
                        ORDER BY h.archived,v.harness DESC,v.revision DESC""")
    return [dict(row) for row in rows]


def version(db, ref, *, starting=False):
    require(isinstance(ref,dict) and type(ref.get('id')) is int and type(ref.get('revision')) is int,
            '请选择 Harness 配置及版本')
    row = db.execute("""SELECT v.*,h.archived FROM lab_harness_versions v
                        JOIN lab_harnesses h ON h.id=v.harness WHERE v.harness=? AND v.revision=?""",
                     (ref['id'],ref['revision'])).fetchone()
    require(row and not (starting and row['archived']), '配置不存在或已归档，请刷新后选择')
    return dict(id=row['harness'],revision=row['revision'],name=row['name'],prompt=row['prompt'],
                skills=json.loads(row['skills']),system=row['system'],actor=row['actor'],created=row['created'])


def snapshot(db, rid):
    replay = db.execute('SELECT effective FROM lab_replays WHERE run_id=?',(rid,)).fetchone()
    if replay:
        return json.loads(replay[0])
    row = db.execute('SELECT harness AS id,revision FROM lab_bindings WHERE run_id=?',(rid,)).fetchone()
    if row:
        return version(db,dict(row))
    trial = db.execute('SELECT effective FROM lab_trials WHERE run_id=?',(rid,)).fetchone()
    return json.loads(trial['effective']) if trial and trial['effective'] else None


def instructions(data):
    prompt = data.get('prompt','')
    require(isinstance(prompt,str) and '\x00' not in prompt,'系统提示词格式错误')
    prompt = prompt.strip()
    raw = data.get('skills',[])
    require(isinstance(raw,list) and len(raw)<=12,'最多组合 12 个 Skill')
    skills = []
    names = set()
    blocks = [prompt] if prompt else []
    for item in raw:
        require(isinstance(item,dict),'Skill 格式错误')
        name = field(item,'name',80)
        require(len(name.splitlines())==1 and name not in names,'Skill 名称须为单行且不能重复')
        names.add(name)
        content = field(item,'content',24000)
        skills.append(dict(name=name,content=content))
        blocks.append(f'## Skill · {name}\n{content}')
    system = '\n\n'.join(blocks)
    require(system,'请填写系统提示词或添加 Skill')
    require(len(system)<=24000,'合并后的系统指令不能超过 24000 字，请精简内容')
    return prompt,skills,system


def change(db, data, actor, stamp):
    action = data.get('action')
    require(action in ('create','edit','archive','restore'),'未知配置操作')
    rev = 1
    if action!='create':
        hid = data.get('id')
        require(type(hid) is int and type(data.get('revision')) is int,'配置编号或版本无效')
        row = db.execute('SELECT * FROM lab_harnesses WHERE id=?',(hid,)).fetchone()
        require(row and row['revision']==data['revision'] and bool(row['archived'])==(action=='restore'),
                '配置已变更，请刷新后重试')
        if action!='edit':
            db.execute('UPDATE lab_harnesses SET archived=? WHERE id=?',(action=='archive',hid))
            return dict(id=hid)
        rev = row['revision']+1
    name = field(data,'name',80)
    require(len(name.splitlines())==1,'配置名称须为单行')
    prompt,skills,system = instructions(data)
    duplicate = db.execute('SELECT id FROM lab_harnesses WHERE name=?',(name,)).fetchone()
    require(not duplicate or (action=='edit' and duplicate['id']==hid),'配置名已存在，请检查配置库及已归档配置')
    if action=='create':
        hid = db.execute('INSERT INTO lab_harnesses(name,revision) VALUES(?,1)',(name,)).lastrowid
    else:
        db.execute('UPDATE lab_harnesses SET name=?,revision=? WHERE id=?',(name,rev,hid))
    db.execute("""INSERT INTO lab_harness_versions(harness,revision,name,prompt,skills,system,actor,created)
                  VALUES(?,?,?,?,?,?,?,?)""",(hid,rev,name,prompt,json.dumps(skills,ensure_ascii=False),system,actor,stamp))
    return dict(id=hid,revision=rev)


def classify(a, b):
    if a['pending'] or b['pending'] or a['score'] is None or b['score'] is None:
        return '待复核'
    if a['score']>=80:
        return '持续通过' if b['score']>=80 else '能力退化'
    return '能力增强' if b['score']>=80 else '持续失败'


def metrics(items):
    counts = Counter(c['change'] for c in items)
    ready = [c for c in items if c['change']!='待复核']
    weight = sum(c['question'].get('weight',1) for c in ready)

    def mean(side):
        if weight:
            return sum(c[side]['score']*c['question'].get('weight',1) for c in ready)/weight

    a,b = mean('base'),mean('test')
    return dict(total=len(items),compared=len(ready),counts=counts,
                base=round(a,2) if weight else None,test=round(b,2) if weight else None,
                delta=round(b-a,2) if weight else None)


def comparison(db, rid):
    """只允许实验内部配对，重新读取复核后的分数，不缓存变化分类。"""
    require(type(rid) is int,'实验编号无效')
    link = db.execute("""SELECT b.baseline FROM lab_bindings b JOIN lab_runs a ON a.id=b.baseline
                         JOIN lab_runs t ON t.id=b.run_id WHERE b.run_id=? AND
                         a.status='已完成' AND t.status='已完成'""",(rid,)).fetchone()
    require(link,'请选择两组均已完成的对照实验')
    base = link['baseline']
    def cases(run):
        rows = db.execute('SELECT * FROM lab_cases WHERE run_id=? ORDER BY seq',(run,))
        return [dict(row,checks=[]) for row in rows]

    sides = {base:cases(base),rid:cases(rid)}
    for row in db.execute('SELECT * FROM lab_checks WHERE run_id IN (?,?) ORDER BY id',(base,rid)):
        sides[row['run_id']][row['seq']-1]['checks'].append(dict(row))
    items = []
    require(len(sides[base])==len(sides[rid]),'两组题数不一致')
    for a,b in zip(sides[base],sides[rid]):
        q = a.pop('question')
        require(a['seq']==b['seq'] and q==b.pop('question'),'两组题目或判据不一致')
        change = classify(a,b)
        items.append(dict(seq=a['seq'],question=json.loads(q),base=a,test=b,change=change,
                          delta=None if change=='待复核' else b['score']-a['score']))
    dims = dict.fromkeys(c['question']['dim'] for c in items)
    return dict(baseline=base,variant=rid,harness=snapshot(db,rid),summary=metrics(items),
                dimensions={d:metrics([c for c in items if c['question']['dim']==d]) for d in dims},items=items)
