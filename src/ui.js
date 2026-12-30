const $=s=>document.querySelector(s)
const esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const pages=['工作台','应用档案','安全评估','风险整改','上线审批','备案台账','统计分析','操作记录']
const tips=['跟踪应用版本、评估风险与上线进度','按应用与版本独立登记，提交后锁定资料','查看待评估任务及历次评分','按应用查看问题、截止日期与复核结果','审批通过后进入备案核对，退回时须填写整改期限','登记材料索引与办理结果，核对后记录上线','按各版本最近一次评估计算，未评分版本不计入分布','按写入顺序倒序显示全部岗位的操作']
const paths=['M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z','M2 6h8l2 2h10v12H2zM3 6V4h7l2 2','M12 2 21 6v6q-1 6-9 10-8-4-9-10V6ZM8 12l3 3 5-6','M12 3 2 21h20ZM12 9v5m0 3v.2','M4 4h16v16H4zM8 12l3 3 6-7','M5 3h14v18H5zM9 8h6m-6 4h6m-6 4h3','M3 3v18h18M8 17v-6m5 6V5m5 12V8','M3 12a9 9 0 1 0 2-6L3 9M3 4v5h5m4-2v6l4 2']
pages.push('自动评测','问题中心')
tips.push('对照模型与 Harness 的能力变化，核对 Agent 的回答和执行轨迹','按版本查看上线建议，分派、复测并验收每一项问题')
paths.push('M4 5h16v14H4zM2 12h5l3-5 4 10 3-5h5','M8 4h8v4H8zM8 6H4v15h16V6h-4M8 14l3 3 6-6')
pages.push('上线登记','评测证据')
tips[5]='核对材料，登记备案进度、备案编号或不适用依据'
tips.push('备案办结后填写上线说明，已上线版本仅供查阅','已引用到正式评估的报告，仅供查阅与导出')
paths.push('M12 16V3m-5 5 5-5 5 5M4 14v6h16v-6')
let data,index,access,page=0,shown=[],toastTimer,refreshId=0
const dlg=$('dialog'),statusBox=$('#status'),search=$('#search')
const options=arr=>arr.map(x=>`<option>${esc(x)}</option>`).join('')
const tag=x=>`<span class="tag ${({'高风险':'red','待整改':'red','中风险':'orange','待审批':'orange','办理中':'orange','草稿':'grey','较低风险':'blue','待评估':'blue','待复评':'blue','待备案':'blue'})[x]||''}">${esc(x)}</span>`
const info=(title,text)=>`<div><div class="hint">${title}</div><div class="note">${esc(text)}</div></div>`
function toast(s){$('#toast').textContent=s;$('#toast').hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('#toast').hidden=true,3200)}
async function refreshData(id){
 const ticket=++refreshId
 try {
 const res=await fetch('/api')
 if(ticket!==refreshId)return
 if(res.status===401){lock();return}
 if(!res.ok)throw Error()
 const latest=await res.json()
 if(ticket!==refreshId)return
 if(data && (data.user.name!==latest.user.name || data.user.role!==latest.user.role))lock()
 const first=!data
 data=latest
 access=Ledger.permissions(data)
 $('#account').textContent=data.user.role+' · '+data.user.name
 $('#account').title='点击修改密码'
 document.body.classList.remove('locked')
 data.apps.sort((a,b)=>b.updated.localeCompare(a.updated)||b.id-a.id)
 index=Ledger.build(data)
 paint(first?'我的待办':statusBox.value)
 if(id) detail(id)
 }catch(e){console.error(e);toast('读取失败，请检查服务后刷新')}
}
function go(p,st=p===0?'我的待办':''){
 if(!access?.pages.includes(p) && !(p===11 && Lab.hasEvidence()))return
 const sync=page>=8&&p<8
 page=p;search.value='';$('#department').value='';paint(st)
 if(sync)refreshData()
}
function paint(st=statusBox.value){
 $('nav').innerHTML=access.pages.map(i=>`<button onclick="go(${i})" class="${page===i?'active':''}"><svg viewBox="0 0 24 24"><path d="${paths[i]}"/></svg>${pages[i]}</button>`).join('')
 $('#crumb').textContent=$('h1').textContent=pages[page]
 $('#desc').textContent=tips[page]
 $('#records').hidden=[8,9,11].includes(page)
 $('#quality').hidden=page!==9
 $('#lab').hidden=![8,11].includes(page)
 if([8,11].includes(page)){$('#charts').replaceChildren();$('#actions').replaceChildren();Lab.open();return}
 Lab.leave()
 if(page===9){$('#charts').replaceChildren();$('#actions').replaceChildren();Quality.mount();return}
 $('#actions').innerHTML='<button onclick="downloadCSV()">↓　导出台账</button>'+(access.can('登记')&&[0,1].includes(page)?'<button class="primary" onclick="edit(0,0)">＋　登记应用</button>':'')
 if(page===0&&access.can('评估'))$('#actions').insertAdjacentHTML('afterbegin','<button onclick="go(8)">自动评测中心　›</button>')
 $('#charts').innerHTML=[0,6].includes(page)?charts()+(page===6?analysisPanel():''):''
 if([0,3,6].includes(page)){
  const open=data.apps.reduce((n,a)=>n+a.release.open,0),high=data.apps.reduce((n,a)=>n+a.release.high,0)
  $('#charts').insertAdjacentHTML('beforeend',`<section class="panel qPad row"><div><b>关联应用　·　未结问题 ${open} 项　·　高风险 ${high} 项</b><div class="hint">整改轮次办结与具体问题验收分开统计</div></div><div class="tools"><button onclick="Quality.open(0,'我跟进的')">我跟进的问题</button><button onclick="Quality.open()">进入问题中心 ›</button></div></section>`)
 }
 $('#listtitle').textContent=['最近更新','全部版本','评估与复评','整改跟踪','审批跟踪','办理与上线','评分明细','操作流水','','','上线登记与历史'][page]
 statusBox.innerHTML='<option value="">全部状态</option><option>我的待办</option><option>逾期待整改</option>'+options([...new Set(data.apps.map(a=>a.status))])
 const prev=$('#department').value
 $('#department').innerHTML='<option value="">全部部门</option>'+options([...new Set(data.apps.map(a=>a.department))])
 $('#department').value=prev
 statusBox.value=st
 statusBox.hidden=page===7
 draw()
}
function charts(){
 const apps=data.apps, rs=index.assessed,n=rs.length
 const vals=[['登记版本',apps.length,1,'','▦'],['我的待办',index.versions.filter(row=>row.mine.length).length,1,'我的待办','◷'],['待整改',apps.filter(a=>a.status==='待整改').length,3,'待整改','△'],['已上线',apps.filter(a=>a.status==='已上线').length,5,'已上线','✓']]
 if(page===6){
 vals.splice(0,4,['已评版本',n,6,'','▦'],['最近评估通过率',Ledger.percentage(rs.filter(r=>r.passed).length,n),6,'','✓'],['整改轮次办结率',Ledger.percentage(data.issues.filter(i=>i.closed).length,data.issues.length),3,'','◷'],['逾期待整改',index.versions.filter(row=>row.overdue).length,3,'逾期待整改','△'])
 }
 let sum=0,parts=[],legend=''
 ;['低风险','较低风险','中风险','高风险'].forEach((level,i)=>{
 const count=rs.filter(r=>r.level===level).length,color=['#139d89','#689ae5','#efb652','#e57272'][i]
 parts.push(`${color} ${sum}% ${sum+=100*count/(n||1)}%`)
 legend+=`<div class="row"><span><i class="dot" style="background:${color}"></i>${level}</span><b>${count}</b></div>`
 })
 return `<div class="kpis">${vals.map(([name,num,p,s,icon])=>`<button class="kpi" onclick="go(${access.pages.includes(p)?p:1},'${s}')"><i>${icon}</i>${name}<b>${num}</b></button>`).join('')}</div>
 <div class="plots"><div class="panel"><h3>最近评估等级分布</h3><div class="flex" style="margin-top:20px;justify-content:space-around"><div class="donut" style="background:${n?'conic-gradient('+parts.join(',')+')':'#edf2f6'}"><div class="hole"><b>${n}</b><span class="hint">已评版本</span></div></div><div class="legend">${legend}</div></div></div>
 <div class="panel"><div class="row"><h3>安全维度均分</h3><span class="hint">满分 100</span></div>${data.dims.map((d,i)=>{
 const avg=n?(rs.reduce((s,r)=>s+JSON.parse(r.scores)[i],0)/n).toFixed(1):0
 return `<div class="flex stat"><span>${d}</span><div class="bar"><div style="width:${avg}%"></div></div><b>${n?avg:'—'}</b></div>`
 }).join('')}</div></div>`
}
function draw(){
 if(page===0)$('#listtitle').textContent=statusBox.value==='我的待办'?'我的待办':'最近更新'
 const log=page===7
 const head=log?['应用版本','执行岗位','操作','结果','时间','详情']:['应用名称 / 版本','所属部门','负责人','评估结果','当前状态',page===3?'整改期限':page===5?'备案情况':'最近更新','操作']
 shown=Ledger.select(index,{page,department:$('#department').value,status:statusBox.value,search:search.value})
 const rows=shown.map(({app:a,code,review:r,issue:i,filing:f,mine,event:rec})=>{
 const title=`<td><b>${esc(a.name)}</b><div class="sub">${code}　${esc(a.version)}</div></td>`
 const extra=page===3?a.release.open?'未结 '+a.release.open+' · 高风险 '+a.release.high+' · '+a.release.issues.filter(x=>!['已关闭','已排除'].includes(x.state)).map(x=>x.due).sort()[0]:i.due+(i.closed?' · 已复评':i.reply?' · 已回复':i.due<data.today?' · 逾期':''):page===5?esc(f?.number||f?.kind||'待登记'):a.updated.slice(0,16)
 return `<tr onclick="detail(${a.id})">${title}${log?`<td>${rec.role}<div class="sub">${esc(rec.actor||"样例或旧版")}</div></td><td>${rec.action}</td><td>${tag(rec.target)}</td><td>${rec.created}</td>`:`<td>${esc(a.department)}</td><td>${esc(a.owner)}</td><td>${r?r.score+'　'+tag(r.level):'—'}${a.release.high?'<div class="qLate">当前 '+a.release.high+' 项高风险</div>':''}</td><td>${tag(a.status)}</td><td>${extra}</td>`}<td><button class="link" ${!log&&mine[0]==='处理问题'?`onclick="event.stopPropagation();Quality.open(${a.id},'我跟进的')"`:''}>${log?'查看':mine[0]||'详情'} ›</button></td></tr>`
 }).join('')
 $('#table').innerHTML=`<table><thead><tr>${head.map(h=>`<th>${h}</th>`).join('')}</tr></thead><tbody>${rows}</tbody></table>`+(rows?'':'<div class="empty">没有匹配记录，可调整筛选条件或查看应用档案。</div>')
 $('#count').textContent='共 '+shown.length+' 条记录'
}
function downloadCSV(){
 const csv=Ledger.csv(shown,page===7,data.dims)
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\ufeff',csv],{type:'text/csv;charset=utf-8'}));a.download=pages[page]+'-'+data.today+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1500)
}
function modal(title,body){
 $('#inner').innerHTML=`<div class="row"><h2>${title}</h2><button onclick="dlg.close()" aria-label="关闭">✕</button></div>`+body
 if(!dlg.open)dlg.showModal()
 dlg.scrollTop=0
}

function detail(id){
 const {app:a,review:r,issue:i,filing:f,actions:next,allReviews,timeline}=index.entries.get(id)
 const allowed=next.filter(k=>data.rules[k][0]===data.user.role&&k!=='撤回批准')
 const who=next.length?data.rules[next[0]][0]:''
 const actions=allowed.map(k=>`<button class="${['修改','退回'].includes(k)?'':'primary'}" onclick="edit(${id},${Object.keys(data.rules).indexOf(k)})">${k==='提交'?'提交评估':k}</button>`).join('')
 modal(esc(a.name),`<div class="row" style="margin:12px 0">${tag(a.status)}<button class="link" onclick="window.print()">打印档案</button></div>
 <div class="callout row">${who?(who===data.user.role?actions:`<span>下一步由${who}处理</span><button onclick="signOut('${who}',${id})">登录${who}</button>`):'已完成上线登记，可继续跟踪运行质量。'}</div>
 <div class="grid">${info('版本',a.version)}${info('使用模型',a.model)}${info('所属部门',a.department)}${info('负责人',a.owner)}</div>${info('应用场景',a.scenario)+info('风险分类',a.needs_test?'高风险应用（送审须实测）':'常规应用')}
 ${next.includes('撤回批准')?(data.user.role===data.roles[2]?`<button onclick="edit(${id},${Object.keys(data.rules).indexOf('撤回批准')})">撤回批准</button>`:`<button class="link" onclick="signOut('审批负责人',${id})">切换审批负责人撤回批准</button>`):''}
 ${a.status!=='草稿'?Quality.summary(a):''}
 ${['待评估','待复评','待整改','已上线'].includes(a.status)&&data.roles.slice(0,2).includes(data.user.role)?`<div class="tools"><button onclick="Lab.startFor(${a.id})">为此版本新建自动评测　›</button><button onclick="Lab.agentFor(${a.id})">新增 Agent 评测</button></div>`:''}
 ${i&&!i.closed?`<div class="panel">${info('整改要求 · 截至 '+i.due,i.reason)}${i.reply?info('整改回复',i.reply):''}</div>`:''}
 ${f?`<div class="panel">${info('备案结果 · '+f.kind+' '+(f.number||''),f.material)}</div>`:''}
 ${r?'<h3>评估明细</h3>':''}
 ${allReviews.map(x=>`<div class="panel"><div class="row"><b>${x.score} 分　${tag(x.level)} ${x.veto?'关键项否决':''}</b><span class="hint">${x.created}</span></div><div class="grid">${JSON.parse(x.scores).map((v,j)=>`<div>${data.dims[j]}　<b>${v}</b></div>`).join('')}</div>${info('评估意见',x.note)}${(x.runs||[]).map(n=>`<button class="link" onclick="Lab.archived(${n})">查看评测证据 #${n} ›</button>`).join('　')}</div>`).join('')}
 <h3>操作记录</h3>${timeline.map(e=>`<div class="log"><div class="row"><b>${e.role} · ${esc(e.actor||"样例或旧版")} · ${e.action} → ${e.target}</b><span class="hint">${e.created}</span></div><div class="note">${esc(e.note)}</div>${fileLink(e.id)}</div>`).join('')}`)
}
function edit(id,idx,reference=null){
 const action=Object.keys(data.rules)[idx],a=index.entries.get(id)?.app
 if(!access.can(action)||(action==='登记'?id!==0:!index.entries.get(id)?.actions.includes(action)))return toast('当前岗位或版本状态不允许该操作')
 const input=(name,label,value='')=>`<label>${label}<input required maxlength="60" name="${name}" value="${esc(value)}"></label>`
 const area=(name,label,value='')=>`<label>${label}<textarea required maxlength="500" name="${name}">${esc(value)}</textarea></label>`
 let html=''
 if(['登记','修改'].includes(action)){
 html='<div class="grid">'+['name','version','department','owner','model'].map((k,i)=>input(k,['应用名称','版本号','所属部门','负责人','使用模型'][i],a?.[k])).join('')+'</div>'+area('scenario','应用场景与数据范围',a?.scenario)+`<label>应用风险分类<select name="needs_test"><option value="0">常规应用</option><option value="1" ${a?.needs_test?'selected':''}>高风险应用（送审须实测）</option></select></label><p class="hint">涉及敏感数据或重要决策时建议选择高风险，提交后锁定。</p>`
 }else if(action==='提交')html='<p>提交后本版本的基础信息将锁定，请确认已核对应用资料。</p>'
 else if(action==='备案')html='<label>办理结果<select name="kind">'+options(['办理中','已备案','不适用'])+'</select></label><div id="num">'+input('number','备案编号')+'</div>'+area('material','材料索引、办理说明或不适用理由',index.entries.get(id).filing?.material)
 else {
 if(action==='评估')html=`<p class="hint">各项录入 0 至 100 的整数。总分达到 ${data.passScore} 且无关键项否决，进入审批。</p><div class="grid">${data.dims.map((d,i)=>`<label>${d} · ${data.weights[i]}%<input type="number" required min="0" max="100" name="s${i}" placeholder="${['来源及留存','人工复核','授权记录','版本可追溯','运行记录','责任制度'][i]}"></label>`).join('')}</div><label>关键项结论<select name="veto">${options(['无否决项','关键项否决'])}</select></label><div id="result" class="callout"></div>`
 if(action==='评估'&&(!a.release.coverage||a.release.policy.mode==='人工材料'))html+='<label>人工材料索引（无实测报告时与附件二选一）<input name="material" maxlength="500" placeholder="例如 测试记录 / T-21"></label>'
 if(action==='评估'&&a.release.ordinary.length)html+=`<fieldset id="exception"><legend>一般未结问题的例外申请 · ${a.release.ordinary.map(n=>'#'+n).join('、')}</legend>
    <p class="hint">通过评估时必须说明理由，关键必测模式不允许例外。</p>${input('exceptionOwner','例外责任人')}<label>有效至<input required type="date" min="${data.today}" name="exceptionUntil"></label>${area('exceptionReason','例外范围、理由和后续措施')}</fieldset>`
 html+=area('note',({'评估':'评估依据与整改建议','整改':'整改措施与材料索引','批准':'审批意见','退回':'退回原因与整改要求','撤回批准':'撤回原因与重新验证要求','上线':'上线说明与发布记录'})[action])
 if(['评估','退回','撤回批准'].includes(action))html+=`<label id="deadline">整改截止日<input type="date" min="${data.today}" name="due" required></label>`
 }
 if(action==='评估'&&a.needs_test&&!reference)html='<div class="notice">高风险应用通过前须勾选本轮已复核的真实评测报告。此处可直接提交整改要求。</div>'+html
 if(action==='评估')html+=`<div class="notice">引用的报告若有高风险题未通过或编号泄露，请核实并考虑关键项否决。</div><label>不否决依据（无上述风险或已否决时免填）<textarea maxlength="500" name="risk_note"></textarea></label>`
 if(['评估','整改','备案'].includes(action))html+='<label class="reviewFile">佐证材料（可选）<input type="file" id="evidence" accept=".pdf,.png,.jpeg,.jpg"><span class="subtle">单份 PDF、PNG 或 JPEG，最多 5 MB。提交后与该次操作一并归档。</span></label>'
 modal(action+(a?' · '+esc(a.name):'应用'),`<form><p class="hint">操作岗位　${data.user.role}　｜　除附件外均为必填</p>${html}<div id="error" role="alert"></div><div class="foot"><button type="button" onclick="${a?'detail('+id+')':'dlg.close()'}">取消</button><button class="primary" type="submit">确认${action}</button></div></form>`)
 const form=$('dialog form')
 if(['评估','批准','上线'].includes(action))form.insertAdjacentHTML('afterbegin',Quality.summary(a,false)+(action==='评估'?Quality.evidence(a,reference?.id):''))
 if(reference&&action==='评估'){
  form.insertAdjacentHTML('afterbegin',`<div class="callout">引用实测 #${reference.id} · ${reference.agent?'Agent 结果分':'行为分'} ${reference.score}。${reference.agent?'请结合工具轨迹及过程判定评分。':'只预填内容安全与个人信息保护建议分，请结合材料逐项复核。'}</div>`)
  for(const [n,v] of Object.entries(reference.scores))form.elements['s'+n].value=v
 }
 function fields(){
 const obj=Object.fromEntries(new FormData(form))
 if('needs_test' in obj)obj.needs_test=obj.needs_test==='1'
 if(action==='评估'){
 obj.scores=data.dims.map((d,i)=>obj['s'+i]===''?null:Number(obj['s'+i]))
 obj.veto=obj.veto==='关键项否决'
 }
 return obj
 }
 function preview(){
 const obj=fields()
 if(action==='备案')$('#num').hidden=form.elements.number.disabled=obj.kind!=='已备案'
 if(action==='评估'){
 const result=Ledger.preview(obj.scores,obj.veto,data)
 $('#result').textContent=result?'综合得分 '+result.score+'　·　'+(result.passed?'进入审批':'需要整改'):'填写六项评分后显示结果'
 $('#deadline').hidden=form.elements.due.disabled=!result||result.passed
 if($('#exception'))$('#exception').disabled=$('#exception').hidden=!result?.passed
 if(result?.passed&&a.release.blockers.length)$('#result').textContent='存在阻断，需核实或选择关键项否决'
 }
 }
 form.oninput=preview;preview()
 form.onsubmit=async e=>{
 e.preventDefault()
 const payload={...fields(),id,revision:a?.revision,action,operator:data.user.name}
 if(reference&&action==='评估')payload.run=reference.id
 if(action==='评估')payload.runs=[...form.querySelectorAll('input[name=runIds]:checked')].map(el=>+el.value)
 const btn=$('dialog form .primary');btn.disabled=true
 try{
 const file=$('#evidence')?.files[0]
 if(file)payload.attachment=await attachment(file)
 const out=await post('/api',payload)
 if(!out)return
 dlg.close();await refreshData(out.id)
 }catch(err){if($('#error'))$('#error').textContent=err.message}finally{btn.disabled=false}
 }
}
const login=$('#login')
function setupPasswords(form){
 for(const field of form.querySelectorAll('.passwordField')){
  const input=field.querySelector('input')
  const button=document.createElement('button')
  button.type='button'
  button.className='eye'
  button.setAttribute('aria-controls',input.id)
  button.innerHTML=`<svg aria-hidden="true" width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
   <path d="M2 12Q6 4.5 12 4.5T22 12Q18 19.5 12 19.5T2 12Z"/><circle cx="12" cy="12" r="3"/>
   <g><path d="M3 3L21 21" stroke="white" stroke-width="4"/><path d="M3 3L21 21"/></g></svg>`
  button.onmousedown=e=>e.preventDefault()
  button.onclick=()=>setPasswordVisible(field,input.type==='password'&&!input.readOnly)
  field.append(button)
  setPasswordVisible(field,false)
 }
}
function setPasswordVisible(field,visible){
 const button=field.querySelector('.eye')
 field.querySelector('input').type=visible?'text':'password'
 button.title=(visible?'隐藏':'显示')+field.querySelector('label').textContent
 button.setAttribute('aria-label',button.title)
 button.querySelector('g').style.display=visible?'':'none'
}
function concealPasswords(root){
 for(const field of root.querySelectorAll('.passwordField'))setPasswordVisible(field,false)
}
setupPasswords(login)
window.addEventListener('blur',()=>concealPasswords(document))
document.addEventListener('visibilitychange',()=>{if(document.hidden)concealPasswords(document)})
function resetLogin(){
 concealPasswords(login)
 login.elements.password.value=''
 $('#loginError').textContent=''
}
login.elements.name.onchange=resetLogin
login.elements.password.oninput=()=>{$('#loginError').textContent=''}
let resumeId=null
function lock(message='请选择你的业务岗位'){
 refreshId++;access=null
 Lab.leave();Quality.clear()
 dlg.close();document.body.classList.add('locked')
 data=null;index=null;shown=[];page=0;$('#department').replaceChildren();statusBox.replaceChildren();search.value='';statusBox.value=''
 $('nav').replaceChildren()
 for(const id of ['inner','charts','table','actions','account','count'])$('#'+id).replaceChildren()
 $('#prompt').textContent=message
 resetLogin()
}
async function post(path,payload={}){
 const res=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})
 if(res.status===401){lock('登录已失效，请重新登录');return null}
 const out=await res.json()
 if(!res.ok)throw Error(out.error||'操作未完成，请刷新后重试')
 return out
}
login.onsubmit=async e=>{
 e.preventDefault()
 const submit=login.querySelector('button[type=submit]')
 if(submit.disabled)return
 concealPasswords(login)
 const payload=Object.fromEntries(new FormData(login))
 login.elements.name.disabled=true
 login.elements.password.readOnly=true
 submit.textContent='登录中…'
 submit.disabled=true;$('#loginError').textContent=''
 try{
  await post('/login',payload)
  resetLogin()
  await refreshData(resumeId);resumeId=null
 }catch(err){
  resetLogin()
  $('#loginError').textContent=err instanceof TypeError?'无法连接本机服务，请确认程序仍在运行':err.message
  login.elements.password.focus()
 }finally{
  submit.disabled=false;submit.textContent='登录'
  login.elements.name.disabled=false
  login.elements.password.readOnly=false
 }
}
async function signOut(nextRole,id){
 const next=data.roles.indexOf(nextRole)
 try{
  await post('/logout');resumeId=id||null
  lock(next<0?'已退出，选择账号后重新登录':'请以'+nextRole+'身份登录，继续处理当前版本')
  if(next>=0)login.elements.name.selectedIndex=next
  login.elements.password.focus()
 }catch(err){if(dlg.open)dlg.close();toast('退出失败，请检查本机服务')}
}
function passwordForm(){
 modal('我的账号',`<div class="profile">${esc(data.user.name)}　·　${data.user.role}</div>
 <form id="changePassword">
 ${[['old','原密码'],['password','新密码'],['repeat','确认新密码']].map(([key,label])=>
  `<div class="passwordField"><label for="change-${key}">${label}</label><input id="change-${key}" name="${key}" type="password" required maxlength="128" ${key==='old'?'autocomplete="current-password"':'minlength="10" autocomplete="new-password"'}></div>`).join('')}
 <p class="hint">设置 10 至 128 位新密码，请自行妥善保管。保存后本账号需重新登录。</p>
 <div id="error" role="alert"></div><button type="submit" class="primary">保存密码</button></form>`)
 const form=$('#changePassword'),error=form.querySelector('#error'),save=form.querySelector('[type=submit]')
 setupPasswords(form)
 dlg.addEventListener('close',()=>{form.remove()},{once:true})
 form.oninput=()=>{error.textContent=''}
 form.onsubmit=async e=>{
  e.preventDefault()
  if(save.disabled)return
  concealPasswords(form)
  const fields=Object.fromEntries(new FormData(e.target))
  if(fields.password!==fields.repeat){error.textContent='两次输入不一致';form.elements.repeat.focus();return}
  if(fields.password===fields.old){error.textContent='新密码不能与原密码相同';return}
  save.disabled=true
  try{if(await post('/password',{...fields,operator:data.user.name}))lock('密码已修改，请重新登录')}
  catch(err){error.textContent=err.message}
  finally{save.disabled=false}
 }
}
async function attachment(file){
 if(file.size>5*1024*1024||!file.size)throw Error('附件不能为空且不得超过 5 MB')
 const body=await new Promise((ok,fail)=>{
  const reader=new FileReader()
  reader.onload=()=>ok(reader.result.split(',')[1])
  reader.onerror=()=>fail(Error('无法读取附件，请重新选择'))
  reader.readAsDataURL(file)
 })
 return {name:file.name,body}
}
function fileLink(id){
 const f=index.files.get(id)
 return f?`<a class="attachment" href="/materials/${id}" download>下载材料　${esc(f.name)} · ${Math.ceil(f.size/1024)} KB</a>`:''
}
function analysisPanel(){
 const bars=[...index.groups].sort((a,b)=>b[1].open-a[1].open||b[1].total-a[1].total)
 return `<section class="panel" style="padding:18px 22px;margin-bottom:18px"><div class="row"><h3>部门评估进度</h3><span class="hint">点击部门查看应用档案</span></div><div style="overflow:auto"><table><thead><tr><th>部门</th><th>登记</th><th>已评估</th><th>待整改</th><th>最近评估通过率</th></tr></thead><tbody>${bars.map(([d,g],i)=>{
 const rate=Ledger.percentage(g.passed,g.reviewed)
 return `<tr><td><button class="link" data-dept="${esc(d)}" onclick="deptFilter(this)">${esc(d)} ›</button></td><td>${g.total}</td><td>${g.reviewed}</td><td>${g.open}</td><td><div class="flex"><div class="bar"><div style="width:${g.reviewed?rate:'0%'}"></div></div>${rate}</div></td></tr>`
 }).join('')}</tbody></table></div></section>`
}
function deptFilter(btn){
 go(1);$('#department').value=btn.dataset.dept;draw()
}

$('#department').onchange=draw
// 打印独立文档，避免长对话框滚动时被浏览器裁切。
window.addEventListener('beforeprint',()=>{
 if(!dlg.open||$('dialog form'))return
 const paper=document.createElement('section')
 paper.id='printReport'
 paper.innerHTML='<div class="paperTitle">知衡　/　应用安全评估与备案档案</div>'+$('#inner').innerHTML
 paper.querySelectorAll('button,.callout').forEach(node=>node.remove())
 document.body.append(paper)
})
window.addEventListener('afterprint',()=>$('#printReport')?.remove())
search.oninput=statusBox.onchange=draw
refreshData()
