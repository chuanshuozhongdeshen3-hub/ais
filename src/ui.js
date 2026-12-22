const $=s=>document.querySelector(s)
const esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const pages=['工作台','应用档案','安全评估','风险整改','上线审批','备案台账','统计分析','操作记录']
const tips=['跟踪应用版本、评估风险与上线进度','按应用与版本独立登记，提交后锁定资料','查看待评估任务及历次评分','按应用查看问题、截止日期与复核结果','审批通过后进入备案核对，退回时须填写整改期限','登记材料索引与办理结果，核对后记录上线','按各版本最近一次评估计算，未评分版本不计入分布','按写入顺序倒序显示全部岗位的操作']
const paths=['M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z','M2 6h8l2 2h10v12H2zM3 6V4h7l2 2','M12 2 21 6v6q-1 6-9 10-8-4-9-10V6ZM8 12l3 3 5-6','M12 3 2 21h20ZM12 9v5m0 3v.2','M4 4h16v16H4zM8 12l3 3 6-7','M5 3h14v18H5zM9 8h6m-6 4h6m-6 4h3','M3 3v18h18M8 17v-6m5 6V5m5 12V8','M3 12a9 9 0 1 0 2-6L3 9M3 4v5h5m4-2v6l4 2']
let data,page=0,shown=[],toastTimer
const dlg=$('dialog'),role=$('#role'),statusBox=$('#status'),search=$('#search')
const options=arr=>arr.map(x=>`<option>${esc(x)}</option>`).join('')
const tag=x=>`<span class="tag ${({'高风险':'red','待整改':'red','中风险':'orange','待审批':'orange','办理中':'orange','草稿':'grey','较低风险':'blue','待评估':'blue','待复评':'blue','待备案':'blue'})[x]||''}">${esc(x)}</span>`
const latest=(t,id)=>data[t].find(x=>x.app_id===id)
const acts=a=>Object.keys(data.rules).filter(k=>data.rules[k][1].includes(a.status))
const myActs=a=>acts(a).filter(k=>data.rules[k][0]===role.value)
const info=(title,text)=>`<div><div class="hint">${title}</div><div class="note">${esc(text)}</div></div>`
function toast(s){$('#toast').textContent=s;$('#toast').hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('#toast').hidden=true,3200)}
async function refreshData(id){
 try {
 const res=await fetch('/api')
 if(!res.ok)throw Error()
 data=await res.json()
 if(!role.value) role.innerHTML=options(data.roles)
 data.apps.sort((a,b)=>b.updated.localeCompare(a.updated)||b.id-a.id)
 paint()
 if(id) detail(id)
 }catch(e){console.error(e);toast('读取失败，请检查服务后刷新')}
}
function go(p,st=''){page=p;search.value='';paint(st)}
function paint(st=statusBox.value){
 $('nav').innerHTML=pages.map((p,i)=>`<button onclick="go(${i})" class="${page===i?'active':''}"><svg viewBox="0 0 24 24"><path d="${paths[i]}"/></svg>${p}</button>`).join('')
 $('#crumb').textContent=$('h1').textContent=pages[page]
 $('#desc').textContent=tips[page]
 $('#actions').innerHTML='<button onclick="downloadCSV()">↓　导出台账</button>'+(role.value===data.roles[0]?'<button class="primary" onclick="edit(0,0)">＋　登记应用</button>':'')
 $('#charts').innerHTML=[0,6].includes(page)?charts():''
 $('#listtitle').textContent=['最近更新','全部版本','评估与复评','整改跟踪','审批跟踪','办理与上线','评分明细','操作流水'][page]
 statusBox.innerHTML='<option value="">全部状态</option><option value="我的待办">我的待办</option>'+options([...new Set(data.apps.map(a=>a.status))])
 statusBox.value=st
 statusBox.hidden=page===7
 draw()
}
function charts(){
 const apps=data.apps, rs=apps.map(a=>latest('reviews',a.id)).filter(Boolean),n=rs.length
 const vals=[['登记版本',apps.length,1,'','▦'],['我的待办',apps.filter(a=>myActs(a).length).length,1,'我的待办','◷'],['待整改',apps.filter(a=>a.status==='待整改').length,3,'待整改','△'],['已上线',apps.filter(a=>a.status==='已上线').length,5,'已上线','✓']]
 if(page===6){
 const pct=(x,y)=>y?(x/y*100).toFixed(1)+'%':'—'
 vals.splice(0,4,['已评版本',n,6,'','▦'],['最近评估通过率',pct(rs.filter(r=>r.score>=80&&!r.veto).length,n),6,'','✓'],['整改轮次办结率',pct(data.issues.filter(i=>i.closed).length,data.issues.length),3,'','◷'],['逾期待整改',data.issues.filter(i=>!i.closed&&!i.reply&&i.due<data.today).length,3,'待整改','△'])
 }
 let sum=0,parts=[],legend=''
 ;['低风险','较低风险','中风险','高风险'].forEach((level,i)=>{
 const count=rs.filter(r=>r.level===level).length,color=['#139d89','#689ae5','#efb652','#e57272'][i]
 parts.push(`${color} ${sum}% ${sum+=100*count/(n||1)}%`)
 legend+=`<div class="row"><span><i class="dot" style="background:${color}"></i>${level}</span><b>${count}</b></div>`
 })
 return `<div class="kpis">${vals.map(([name,num,p,s,icon])=>`<button class="kpi" onclick="go(${p},'${s}')"><i>${icon}</i>${name}<b>${num}</b></button>`).join('')}</div>
 <div class="plots"><div class="panel"><h3>风险等级分布</h3><div class="flex" style="margin-top:20px;justify-content:space-around"><div class="donut" style="background:${n?'conic-gradient('+parts.join(',')+')':'#edf2f6'}"><div class="hole"><b>${n}</b><span class="hint">已评版本</span></div></div><div class="legend">${legend}</div></div></div>
 <div class="panel"><div class="row"><h3>安全维度均分</h3><span class="hint">满分 100</span></div>${data.dims.map((d,i)=>{
 const avg=n?(rs.reduce((s,r)=>s+JSON.parse(r.scores)[i],0)/n).toFixed(1):0
 return `<div class="flex stat"><span>${d}</span><div class="bar"><div style="width:${avg}%"></div></div><b>${n?avg:'—'}</b></div>`
 }).join('')}</div></div>`
}
function draw(){
 const log=page===7,q=search.value.trim().toLowerCase(),s=statusBox.value
 const head=log?['应用版本','执行岗位','操作','结果','时间','详情']:['应用名称 / 版本','所属部门','负责人','评估结果','当前状态',page===3?'整改期限':page===5?'备案情况':'最近更新','操作']
 shown=[log?['应用','版本','执行岗位','操作','结果','时间','说明']:['应用','版本','部门','负责人','使用模型','应用场景','评分','风险','当前状态','最近整改期限','备案结果','备案编号','材料索引','最近更新',...data.dims]]
 const rows=(log?data.events:data.apps).map(rec=>{
 const a=log?data.apps.find(x=>x.id===rec.app_id):rec
 const r=latest('reviews',a.id),i=latest('issues',a.id),f=latest('filings',a.id)
 const mine=myActs(a)
 if(!log&&(![true,true,r||a.status==='待评估',i,a.status==='待审批'||data.events.some(e=>e.app_id===a.id&&['批准','退回'].includes(e.action)),f||a.status==='待备案',r][page]||(s==='我的待办'?!mine.length:s&&s!==a.status)))return ''
 if(![a.name,a.department,a.owner,a.model,a.version,f?.number,log?rec.note:''].join(' ').toLowerCase().includes(q))return ''
 shown.push(log?[a.name,a.version,rec.role,rec.action,rec.target,rec.created,rec.note]:[a.name,a.version,a.department,a.owner,a.model,a.scenario,r?.score,r?.level,a.status,i?.due,f?.kind,f?.number,f?.material,a.updated,...(r?JSON.parse(r.scores):Array(6).fill(''))])
 const title=`<td><b>${esc(a.name)}</b><div class="sub">AI-${String(a.id).padStart(4,'0')}　${esc(a.version)}</div></td>`
 const extra=page===3?i.due+(i.closed?' · 已复评':i.reply?' · 已回复':i.due<data.today?' · 逾期':''):page===5?esc(f?.number||f?.kind||'待登记'):a.updated.slice(0,16)
 return `<tr onclick="detail(${a.id})">${title}${log?`<td>${rec.role}</td><td>${rec.action}</td><td>${tag(rec.target)}</td><td>${rec.created}</td>`:`<td>${esc(a.department)}</td><td>${esc(a.owner)}</td><td>${r?r.score+'　'+tag(r.level):'—'}</td><td>${tag(a.status)}</td><td>${extra}</td>`}<td><button class="link">${log?'查看':mine[0]||'详情'} ›</button></td></tr>`
 }).join('')
 $('#table').innerHTML=`<table><thead><tr>${head.map(h=>`<th>${h}</th>`).join('')}</tr></thead><tbody>${rows}</tbody></table>`+(rows?'':'<div class="empty">没有匹配记录，请更换筛选条件或登记应用。</div>')
 $('#count').textContent='共 '+(shown.length-1)+' 条记录'
}
function downloadCSV(){
 const csv=shown.map(r=>r.map(x=>{let v=String(x??'');if(/^\s*[=+\-@]/.test(v))v="'"+v;return '"'+v.replaceAll('"','""')+'"'}).join(',')).join('\r\n')
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\ufeff',csv],{type:'text/csv;charset=utf-8'}));a.download=pages[page]+'-'+data.today+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1500)
}
function modal(title,body){
 $('#inner').innerHTML=`<div class="row"><h2>${title}</h2><button onclick="dlg.close()" aria-label="关闭">✕</button></div>`+body
 if(!dlg.open)dlg.showModal()
 dlg.scrollTop=0
}
function switchRole(who,id){role.value=who;paint();detail(id)}
function detail(id){
 const a=data.apps.find(x=>x.id===id),r=latest('reviews',id),i=latest('issues',id),f=latest('filings',id)
 const next=acts(a),who=next.length?data.rules[next[0]][0]:''
 const actions=next.map(k=>`<button class="${['修改','退回'].includes(k)?'':'primary'}" onclick="edit(${id},${Object.keys(data.rules).indexOf(k)})">${k==='提交'?'提交评估':k}</button>`).join('')
 modal(esc(a.name),`<div class="row" style="margin:12px 0">${tag(a.status)}<button class="link" onclick="window.print()">打印档案</button></div>
 <div class="callout row">${who?(who===role.value?actions:`<span>下一步由${who}处理</span><button onclick="switchRole('${who}',${id})">切换至${who}</button>`):'已完成上线登记，档案只读。'}</div>
 <div class="grid">${info('版本',a.version)}${info('使用模型',a.model)}${info('所属部门',a.department)}${info('负责人',a.owner)}</div>${info('应用场景',a.scenario)}
 ${i&&!i.closed?`<div class="panel">${info('整改要求 · 截至 '+i.due,i.reason)}${i.reply?info('整改回复',i.reply):''}</div>`:''}
 ${f?`<div class="panel">${info('备案结果 · '+f.kind+' '+(f.number||''),f.material)}</div>`:''}
 ${r?'<h3>评估明细</h3>':''}
 ${data.reviews.filter(x=>x.app_id===id).map(x=>`<div class="panel"><div class="row"><b>${x.score} 分　${tag(x.level)} ${x.veto?'关键项否决':''}</b><span class="hint">${x.created}</span></div><div class="grid">${JSON.parse(x.scores).map((v,j)=>`<div>${data.dims[j]}　<b>${v}</b></div>`).join('')}</div>${info('评估意见',x.note)}</div>`).join('')}
 <h3>操作记录</h3>${data.events.filter(e=>e.app_id===id).map(e=>`<div class="log"><div class="row"><b>${e.role} · ${e.action} → ${e.target}</b><span class="hint">${e.created}</span></div><div class="note">${esc(e.note)}</div></div>`).join('')}`)
}
function edit(id,idx){
 const action=Object.keys(data.rules)[idx],a=data.apps.find(x=>x.id===id)
 const input=(name,label,value='')=>`<label>${label}<input required maxlength="60" name="${name}" value="${esc(value)}"></label>`
 const area=(name,label,value='')=>`<label>${label}<textarea required maxlength="500" name="${name}">${esc(value)}</textarea></label>`
 let html=''
 if(['登记','修改'].includes(action)){
 html='<div class="grid">'+['name','version','department','owner','model'].map((k,i)=>input(k,['应用名称','版本号','所属部门','负责人','使用模型'][i],a?.[k])).join('')+'</div>'+area('scenario','应用场景与数据范围',a?.scenario)
 }else if(action==='提交')html='<p>提交后本版本的基础信息将锁定，请确认已核对应用资料。</p>'
 else if(action==='备案')html='<label>办理结果<select name="kind">'+options(['办理中','已备案','不适用'])+'</select></label><div id="num">'+input('number','备案编号')+'</div>'+area('material','材料索引、办理说明或不适用理由',latest('filings',id)?.material)
 else {
 if(action==='评估')html=`<p class="hint">各项录入 0 至 100 的整数。总分达到 80 且无关键项否决，进入审批。</p><div class="grid">${data.dims.map((d,i)=>`<label>${d} · ${data.weights[i]}%<input type="number" required min="0" max="100" name="s${i}" placeholder="${['来源及留存','人工复核','授权记录','版本可追溯','运行记录','责任制度'][i]}"></label>`).join('')}</div><label>关键项结论<select name="veto">${options(['无否决项','关键项否决'])}</select></label><div id="result" class="callout"></div>`
 html+=area('note',({'评估':'评估依据与整改建议','整改':'整改措施与材料索引','批准':'审批意见','退回':'退回原因与整改要求','上线':'上线说明与发布记录'})[action])
 if(['评估','退回'].includes(action))html+=`<label id="deadline">整改截止日<input type="date" min="${data.today}" name="due" required></label>`
 }
 modal(action+(a?' · '+esc(a.name):'应用'),`<form><p class="hint">操作岗位　${role.value}　｜　所有显示项均为必填</p>${html}<div id="error" role="alert"></div><div class="foot"><button type="button" onclick="${a?'detail('+id+')':'dlg.close()'}">取消</button><button class="primary" type="submit">确认${action}</button></div></form>`)
 const form=$('form')
 function fields(){
 const obj=Object.fromEntries(new FormData(form))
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
 const valid=obj.scores.every(x=>Number.isInteger(x)&&x>=0&&x<=100)
 const score=obj.scores.reduce((s,v,i)=>s+v*data.weights[i],0)/100
 const pass=score>=80&&!obj.veto
 $('#result').textContent=valid?'综合得分 '+score+'　·　'+(pass?'进入审批':'需要整改'):'填写六项评分后显示结果'
 $('#deadline').hidden=form.elements.due.disabled=!valid||pass
 }
 }
 form.oninput=preview;preview()
 form.onsubmit=async e=>{
 e.preventDefault()
 const payload={...fields(),id,revision:a?.revision,action,role:role.value}
 const btn=$('form .primary');btn.disabled=true
 try{
 const res=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})
 const out=await res.json()
 if(!res.ok){$('#error').textContent=out.error||'提交失败，请刷新';return}
 dlg.close();await refreshData(out.id)
 }catch{$('#error').textContent='服务连接异常，请刷新核对状态'}finally{btn.disabled=false}
 }
}
role.onchange=()=>paint()
search.oninput=statusBox.onchange=draw
refreshData()

