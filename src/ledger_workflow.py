"""版本办理规则。调用方负责开启并提交事务，各步骤共用同一连接。"""
import datetime as dt
import json

import materials
from scoring import rating

OWNER, EXPERT, LEADER, CLERK = ROLES = ('应用负责人', '安全评估员', '审批负责人', '备案专员')
RULES = {
    '登记': (OWNER, ()),
    '修改': (OWNER, ('草稿',)),
    '提交': (OWNER, ('草稿',)),
    '评估': (EXPERT, ('待评估', '待复评')),
    '整改': (OWNER, ('待整改',)),
    '批准': (LEADER, ('待审批',)),
    '退回': (LEADER, ('待审批',)),
    '备案': (CLERK, ('待备案', '办理中')),
    '上线': (OWNER, ('待上线',)),
}
FIELDS = ('name', 'version', 'department', 'owner', 'model', 'scenario')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def field(data, key, limit=500):
    value = data.get(key)
    require(isinstance(value, str) and 0 < len(value.strip()) <= limit and '\x00' not in value,
            f'请完整填写必填项，每项不超过 {limit} 字')
    return value.strip()


def save_draft(db, data, app_id, now):
    values = [field(data, key, 500 if key == 'scenario' else 60) for key in FIELDS]
    if app_id is None:
        app_id = db.execute(
            """INSERT INTO apps(name,version,department,owner,model,scenario,status,updated)
               VALUES(?,?,?,?,?,?,'草稿',?)""", (*values, now)).lastrowid
    else:
        db.execute('UPDATE apps SET name=?,version=?,department=?,owner=?,model=?,scenario=? WHERE id=?',
                   (*values, app_id))
    return app_id, ' · '.join(values[:2])


def review(db, data, row, now):
    scores, veto = data.get('scores'), data.get('veto')
    score, level, passed = rating(scores, veto)
    note = field(data, 'note')
    run_id = data.get('run')
    if run_id is not None:
        require(type(run_id) is int, '评测任务编号无效')
        run = db.execute("""SELECT r.*, round(sum(c.score*c.weight)*1.0/sum(c.weight),2) AS avg_score, SUM(c.pending) AS pending,
                           COUNT(*)-COUNT(c.score) AS missing FROM lab_runs r
                           JOIN lab_weighted c ON c.run_id=r.id WHERE r.id=? GROUP BY r.id""",(run_id,)).fetchone()
        require(run and run['app_id']==row['id'] and run['revision']==row['revision'] and
                run['status']=='已完成' and not run['review_id'] and not run['pending'] and
                not run['missing'] and json.loads(run['source'])['kind']!='demo',
                '仅可引用本轮已完成复核的真实评测，请刷新后检查')
        note = f"引用行为评测 #{run_id}（{run['avg_score']:.2f} 分）\n"+note
    review_id = db.execute('INSERT INTO reviews(app_id,scores,veto,score,level,note,created) VALUES(?,?,?,?,?,?,?)',
                           (row['id'], json.dumps(scores), veto, score, level, note, now)).lastrowid
    if run_id is not None:
        db.execute('UPDATE lab_runs SET review_id=? WHERE id=?',(review_id,run_id))
    if row['status'] == '待复评':
        # 复评关闭上一轮。再次未通过时，在同一事务中另开一轮。
        result = db.execute('''UPDATE issues SET closed=?
                               WHERE app_id=? AND closed IS NULL AND reply IS NOT NULL''',
                            (now, row['id']))
        require(result.rowcount == 1, '未找到已回复的整改记录')
    summary = f'{score:g} 分 · {level}' + (' · 关键项否决' if veto else '')
    return ('待审批' if passed else '待整改'), f'{summary}｜{note}'


def reply_to_issue(db, data, app_id):
    note = field(data, 'note')
    result = db.execute('''UPDATE issues SET reply=?
                           WHERE app_id=? AND closed IS NULL AND reply IS NULL''', (note, app_id))
    require(result.rowcount == 1, '未找到待回复的整改记录')
    return '待复评', note


def open_issue(db, data, app_id, reason, now):
    due = field(data, 'due', 10)
    try:
        day = dt.date.fromisoformat(due)
    except ValueError:
        raise ValueError('请填写有效的整改截止日') from None
    require(day.isoformat() == due and due >= now[:10], '截止日期不能早于当日')
    db.execute('INSERT INTO issues(app_id,reason,due) VALUES(?,?,?)', (app_id, reason, due))
    return f'{reason}｜截至 {due}'


def approve(data):
    return '待备案', field(data, 'note')


def return_for_changes(data):
    return '待整改', field(data, 'note')


def file_record(db, data, app_id, now):
    kind = field(data, 'kind')
    require(kind in ('办理中', '已备案', '不适用'), '请指定办理结果')
    number = field(data, 'number', 60) if kind == '已备案' else None
    material = field(data, 'material')
    db.execute('''INSERT INTO filings(app_id,kind,number,material,created) VALUES(?,?,?,?,?)
                  ON CONFLICT(app_id) DO UPDATE SET kind=excluded.kind, number=excluded.number,
                  material=excluded.material, created=excluded.created''',
               (app_id, kind, number, material, now))
    note = '｜'.join(filter(None, (kind, number, material)))
    return ('办理中' if kind == '办理中' else '待上线'), note


def launch(data):
    return '已上线', field(data, 'note')


def change(db, data, now=None, *, actor=None):
    """校验岗位和修订号，一次成功办理只更新一次版本并写一条事件。"""
    action, role = data.get('action'), data.get('role')
    require(isinstance(action, str) and action in RULES and role == RULES[action][0],
            '当前岗位不能执行这项操作')
    now = now or dt.datetime.now().isoformat(' ', timespec='seconds')
    app_id = None
    if action != '登记':
        app_id = data.get('id')
        require(type(app_id) is int and type(data.get('revision')) is int, '记录编号或修订号错误')
        row = db.execute('SELECT * FROM apps WHERE id=?', (app_id,)).fetchone()
        require(row and row['revision'] == data['revision'], '记录已更新或不存在，请刷新')
        require(row['status'] in RULES[action][1], '当前阶段不能执行此操作')

    match action:
        case '登记' | '修改':
            app_id, note = save_draft(db, data, app_id, now)
            status = '草稿'
        case '提交':
            status, note = '待评估', '提交本版本的应用资料'
        case '评估':
            status, note = review(db, data, row, now)
        case '整改':
            status, note = reply_to_issue(db, data, app_id)
        case '批准':
            status, note = approve(data)
        case '退回':
            status, note = return_for_changes(data)
        case '备案':
            status, note = file_record(db, data, app_id, now)
        case '上线':
            status, note = launch(data)
        case _:
            raise ValueError('未定义的办理动作')

    if status == '待整改':
        note = open_issue(db, data, app_id, note, now)
    db.execute('UPDATE apps SET status=?,updated=?,revision=revision+1 WHERE id=?',
               (status, now, app_id))
    event = db.execute('INSERT INTO events(app_id,role,action,note,target,created,actor) VALUES(?,?,?,?,?,?,?)',
                       (app_id, role, action, note, status, now, actor))
    if 'attachment' in data:
        require(action in ('评估', '整改', '备案'), '当前操作不支持附件')
        materials.save(db, event.lastrowid, data['attachment'])
    return app_id
