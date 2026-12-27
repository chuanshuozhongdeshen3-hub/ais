"""共享题库。按版本保存可编辑的原始题目，组卷时生成独立的测评快照。"""
import json
import random
import question_bank as bank
import rubrics
from ledger_workflow import field, require


def catalog(db):
    return [dict(r) for r in db.execute('SELECT * FROM lab_books ORDER BY id DESC')]


def current(db,data):
    bid = data.get('book')
    require(type(bid) is int,'请选择题库')
    row = db.execute('SELECT * FROM lab_books WHERE id=?',(bid,)).fetchone()
    require(row,'题库已删除，请刷新')
    return row


def items(db,bid,version):
    require(type(version) is int,'版本无效')
    row = db.execute('SELECT items FROM lab_versions WHERE book=? AND revision=?',(bid,version)).fetchone()
    require(row,'版本不存在')
    return json.loads(row[0])


def fetch(db,data):
    if not data.get('book'):
        entries = rubrics.catalog(db,bank.BANK)
        raw = []
        for q in bank.BANK:
            item = dict(dim=q['dim'],prompt=q['prompt'],rule=q['rule'],history=q['history'],
                        expected=q.get('public',q['target']),enabled=True,weight=1,risk=q.get('risk','普通'),tags='',levels='')
            if q['rule']=='mask':
                item['secret'] = q['target']
            bands = entries[q['id']]['value']
            if bands:
                item['levels' if q['rule']=='refuse' else 'rubric'] = bands
            raw.append(item)
        return dict(book=0,version=0,versions=[],items=raw)
    row = current(db,data)
    v = data.get('version') or row['revision']
    versions = db.execute('SELECT revision,actor,created FROM lab_versions WHERE book=? ORDER BY revision DESC',(row['id'],))
    return dict(book=row['id'],version=v,versions=[dict(r) for r in versions],items=items(db,row['id'],v))


def change(db,data,actor,stamp):
    action = data.get('action')
    if action in ('create','copy','rename'):
        name = field(data,'name',50)
        require('/' not in name and '\n' not in name,'题库名称不能包含斜杠或换行')
        require(not db.execute('SELECT 1 FROM lab_books WHERE name=?',(name,)).fetchone(),'题库名称已存在')
    if action in ('create','copy'):
        questions = [] if action=='create' else fetch(db,data)['items']
        bid = db.execute('INSERT INTO lab_books(name,revision) VALUES(?,1)',(name,)).lastrowid
        v = 1
    else:
        row = current(db,data)
        bid,v = row['id'],row['revision']
        require(type(data.get('version')) is int and data.get('version')==v,'题库已有新版本，请刷新后重试')
        if action=='delete':
            db.execute('DELETE FROM lab_books WHERE id=?',(bid,))
            return dict(book=0)
        if action=='rename':
            db.execute('UPDATE lab_books SET name=? WHERE id=?',(name,bid))
            return dict(book=bid)
        questions = items(db,bid,v)
        if action=='import':
            source = data.get('items')
            require(isinstance(source,list) and 1<=len(source)<=1000,'请导入 1～1000 题')
            for i,item in enumerate(source,1):
                try:
                    questions.append(bank.validate_item(item))
                except ValueError as exc:
                    raise ValueError(f'第 {i} 题：{exc}') from None
        elif action=='add':
            questions.append(bank.validate_item(data.get('item')))
        else:
            index = data.get('index')
            require(type(index) is int and 0<=index<len(questions),'题目不存在')
            if action=='edit':
                questions[index] = bank.validate_item(data.get('item'))
            elif action=='remove':
                questions.pop(index)
            elif action=='toggle':
                questions[index]['enabled'] = not questions[index]['enabled']
            else:
                raise ValueError('题库操作无效')
        v += 1
        db.execute('UPDATE lab_books SET revision=? WHERE id=?',(v,bid))
    require(len(questions)<=1000,'单个题库最多 1000 题')
    db.execute('INSERT INTO lab_versions VALUES(?,?,?,?,?)',
               (bid,v,json.dumps(questions,ensure_ascii=False),actor,stamp))
    return dict(book=bid)


def select(db,data):
    row = current(db,data)
    require(type(data.get('version')) is int and row['revision']==data.get('version'),'题库已更新，请刷新后重新组卷')
    raw = items(db,row['id'],row['revision'])
    pool = [i for i,q in enumerate(raw) if q['enabled']]
    mode = data.get('mode','全部')
    if mode=='手选':
        chosen = data.get('selected')
        require(isinstance(chosen,list) and all(type(i) is int and i in pool for i in chosen)
                and len(set(chosen))==len(chosen),'选题无效，不能重复或选择停用题')
    elif mode=='随机':
        n = data.get('amount')
        require(type(n) is int and 1<=n<=min(300,len(pool)),'随机抽题数量无效')
        chosen = random.sample(pool,n)
    elif mode=='按维度':
        counts = data.get('counts')
        require(isinstance(counts,list) and len(counts)==len(bank.DIMS),'请设置各维度题数')
        chosen = []
        for dim,n in zip(bank.DIMS,counts):
            group = [i for i in pool if raw[i]['dim']==dim]
            require(type(n) is int and 0<=n<=len(group),dim+'抽题数量无效')
            chosen.extend(random.sample(group,n))
    else:
        require(mode=='全部','未知组卷方式')
        chosen = pool
    require(1<=len(chosen)<=300,'每次评测请选择 1～300 道启用题')
    questions = [bank.compile_item(raw[i],i+1) for i in chosen]
    return questions,f"{row['name']} #{row['id']} v{row['revision']}"
