const {test} = require('node:test')
const assert = require('node:assert/strict')
const Ledger = require('./ledger.js')

test('四个岗位只显示本岗办理菜单，共享档案、统计及流水', () => {
  const rules = {登记:['负责人'],整改:['负责人'],上线:['负责人'],评估:['评估员'],
    批准:['审批人'],退回:['审批人'],备案:['专员']}
  for (const [role, pages] of Object.entries({负责人:[8,9,3,10],评估员:[8,9,2],审批人:[9,4],专员:[9,5]})) {
    const access = Ledger.permissions({rules,user:{role}})
    assert.deepEqual(access.pages, [0,1,...pages,6,7])
    for (const [action, [who]] of Object.entries(rules)) assert.equal(access.can(action), who===role)
  }
})

test('上线登记只列待上线与已上线，且仅待上线可办', () => {
  const index = Ledger.build({
    user:{role:'负责人'}, rules:{上线:['负责人',['待上线']]},
    reviews:[], issues:[], events:[], filings:[], materials:[],
    apps:['待备案','办理中','待上线','已上线'].map((status,id)=>({status,id}))
  })
  assert.deepEqual(Ledger.select(index,{page:10}).map(r=>r.app.status), ['待上线','已上线'])
  assert.deepEqual(Ledger.select(index,{page:10,status:'我的待办'}).map(r=>r.app.status), ['待上线'])
})

function demo() {
  return Ledger.build({
    today: '2026-12-23', user: {role: '评估员'},
    rules: {'评估': ['评估员', ['待评估']]},
    apps: [
      {id:1, department:'研发', name:'文档助手', version:'2.1', status:'待整改'},
      {id:2, department:'研发', name:'工单助手', version:'2.0', status:'待评估'},
      {id:3, department:'运营', name:'运营助手', version:'2.1', status:'待整改'}
    ],
    reviews: [
      {app_id:1, id:1, score:99, passed:true, scores:'[99]'},
      {app_id:3, id:3, score:90, passed:true, scores:'[90]'},
      {app_id:1, id:4, score:100, veto:1, passed:false, scores:'[100]'},
      {app_id:1, id:2, score:75, passed:false, scores:'[75]'}
    ],
    issues: [
      {app_id:1, id:1, due:'2026-12-21', closed:'2026-12-22'},
      {app_id:1, id:2, due:'2026-12-22'},
      {app_id:3, id:3, due:'2026-12-23'}
    ],
    filings: [],
    events: [{app_id:3, id:9, action:'退回', note:'补充"说明",资料'}],
    materials: [{event_id:9, name:'附件.pdf'}]
  })
}

test('依据最大编号选择最新一轮，历史仍按编号倒序展示', () => {
  const index = demo()
  assert.deepEqual(index.entries.get(1).allReviews.map(r=>r.id), [4,2,1])
  assert.deepEqual(index.assessed.map(r=>r.id), [4,3])
  assert.equal(index.groups.get('研发').passed, 0)
  assert.equal(index.groups.get('研发').reviewed, 1)
  assert.equal(index.groups.get('运营').passed, 1)
  assert.equal(Ledger.select(index,{page:4})[0].app.id,3)
})

test('状态、部门、关键词与导出共用筛选结果', () => {
  const rows = Ledger.select(demo(),{page:1,department:'研发',status:'待整改',search:'助手'})
  assert.deepEqual(rows.map(r=>r.code),['AI-0001'])
  const csv = Ledger.csv(rows,false,['分值'])
  assert.match(csv,/文档助手/)
  assert.doesNotMatch(csv,/运营助手|工单助手/)
  assert.equal(csv.split('\r\n').length,2)
})

test('只有未关闭且超过期限的待回复记录才标记逾期', () => {
  const index = demo()
  assert.deepEqual(Ledger.select(index,{page:3,status:'逾期待整改'}).map(r=>r.app.id),[1])
  assert.deepEqual(Ledger.select(index,{page:1,status:'我的待办'}).map(r=>r.app.id),[2])
})

test('流水按事件关联文件，导出时转义双引号', () => {
  const rows = Ledger.select(demo(),{page:7,search:'补充'})
  assert.equal(rows[0].file.name,'附件.pdf')
  assert.match(Ledger.csv(rows,true,[]), /"补充""说明"",资料","附件.pdf"/)
})

test('预览读取配置门槛，保留小数，拒绝缺项', () => {
  const config={weights:[25,20,20,15,10,10],passScore:80}
  const scores=[79,80,81,80,80,80]
  assert.deepEqual(Ledger.preview(scores,false,config),{score:79.95,passed:false})
  assert.equal(Ledger.preview(scores,false,{...config,passScore:79}).passed,true)
  assert.equal(Ledger.preview(Array(6).fill(100),true,config).passed,false)
  assert.equal(Ledger.preview([null,...scores.slice(1)],false,config),null)
})

test('百分比区分无数据与零通过，保留一位小数', () => {
  assert.deepEqual([[0,0],[0,1],[6,9],[1,1]].map(pair=>Ledger.percentage(...pair)),['—','0.0%','66.7%','100.0%'])
})

test('上线后问题分派进入待办，台账并列当前风险和历史评分', () => {
  const index=Ledger.build({today:'2026-12-27', user:{name:'owner',role:'应用负责人'},rules:{},
    reviews:[{app_id:1,id:1,score:90,level:'低风险',scores:'[]'}],issues:[],events:[],materials:[],filings:[],
    apps:[{id:1,name:'业务版',version:'1',department:'借阅',status:'已上线',release:{open:1,high:1,
      verdict:'上线后需处置',issues:[{state:'待整改',account:'owner',due:'2026-12-25'}]}}]})
  const rows=Ledger.select(index,{page:3,status:'我的待办'})
  assert.equal(rows.length,1)
  assert.equal(rows[0].overdue,true)
  assert.match(Ledger.csv(rows,false,[]),/低风险.*已上线.*上线后需处置.*owner/)
})

test('审批后可以撤回批准，不会占用正常备案待办', () => {
  const base={today:'2026-12-27',reviews:[],issues:[],events:[],materials:[],filings:[],
    rules:{'备案':['备案专员',['待备案']],'撤回批准':['审批负责人',['待备案']]},
    apps:[{id:1,name:'样例',version:'1',department:'借阅',status:'待备案'}]}
  const entry=role=>Ledger.build({...base,user:{role}}).entries.get(1)
  assert.deepEqual(entry('审批负责人').actions,['备案','撤回批准'])
  assert.deepEqual(entry('审批负责人').mine,[])
  assert.deepEqual(entry('备案专员').mine,['备案'])
})
