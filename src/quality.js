/* 复测直接复用服务端冻结题目。密钥仅从本次确认窗口提交。 */
const Quality=(()=>{
 let aid=0,ticket=0,snapshot=null,phase='',term=''
 const canEdit=()=>data.roles.slice(0,2).includes(data.user.role)
 const expert=()=>data.user.role===data.roles[1]
 const closed=i=>['已关闭','已排除'].includes(i.state)
 const pick=id=>snapshot.apps.find(a=>a.id===id)
 const call=async(op,body={})=>{
  const out=await post('/lab',{op,...body,operator:data.user.name})
  if(!out)throw Error('请重新登录')
  return out
 }
 const status=i=>`<span class="tag ${closed(i)?'':i.state==='待验收'?'blue':i.severity==='高'?'red':'orange'}">${esc(i.state)}</span>`
 const tagRisk=i=>`<span class="tag ${i.severity==='高'?'red':'grey'}">${i.severity==='高'?'高风险':'一般'}</span>`
 const active=a=>['待评估','待复评','待整改','已上线'].includes(a.status)
 const appLabel=a=>esc(a.name)+' · '+esc(a.version)
 function open(id=0,filter=''){
  dlg.close();aid=id;phase=filter;term='';go(9)
 }
 function clear(){
  ticket++;snapshot=null;viewed=null;reportData=null;aid=0;phase=term=''
  $('#quality').replaceChildren()
 }
 function note(r){
  if(r.returnInfo)return (r.returnInfo.reply?'负责人已回复，请由评估员复核。':'已退回，等待负责人处理。')+r.blockers.map(esc).join('。')
  return r.blockers.length?r.blockers.map(esc).join('。'):r.open||r.pending?
    '请逐项核对未结问题与复核记录，说明处置依据。':!r.coverage?
    '暂无当前构建的有效实测样本。请核对人工材料或补测。':r.assessment&&(r.assessment.veto||r.assessment.score<80)?
    '上轮评估未通过，请结合修复证据重新评估。':'已记录的实测暂无未结异常。请核对覆盖范围及正式评估意见。'
 }
 function summary(a,button=true){
  const r=a.release
  return `<section class="qDecision ${r.returnInfo||r.blockers.length?'qStop':['需要人工核对','等待重新评估'].includes(r.verdict)?'qCheckNeeded':''}">
   <div class="row"><strong>${esc(r.verdict)}</strong>${button?`<button type="button" onclick="Quality.open(${a.id})">查看问题与证据 ›</button>`:''}</div>
   <div>${note(r)}</div>
   ${r.returnInfo?`<div class="qPrivate">整改要求 · 截止 ${esc(r.returnInfo.due)}　${esc(r.returnInfo.reason)} ${r.returnInfo.reply?' / 回复　'+esc(r.returnInfo.reply):''}</div>`:''}
   ${r.waiver?`<div class="qPrivate">一般问题例外 · ${esc(r.waiver.owner)} · 至 ${esc(r.waiver.until_day)} · ${esc(r.waiver.reason)}</div>`:''}
   <div class="hint">${r.generation?'构建 '+r.generation:'初始构建'}　·　已计分 ${r.coverage} 项次　·　待复核 ${r.pending}　·　未结问题 ${r.open}　·　高风险 ${r.high}</div>
   <div class="hint">${esc(r.policy.mode)}　·　独立案例 ${r.uniqueCases}　·　必测通过 ${r.plan.length-r.missing} / ${r.plan.length}　·　本轮引用 ${r.runs.filter(x=>x.cited).length} 份</div>
   ${r.builds.length?`<div class="qPrivate">${info('最近变更',r.builds[0].note)}</div>`:''}
   ${r.mappings.map(x=>`<div class="hint">环境 ${esc(x.original)} → ${esc(x.candidate)}　${esc(x.actor)} 确认<span class="qPrivate"> · ${esc(x.note)}</span></div>`).join('')}
   </section>`
 }
 function evidence(a,selected){
  const rows=a.release.runs.filter(r=>r.eligible)
  if(!rows.length)return ''
  return `<details class="qEvidence" open><summary>可归档的评测证据 · 可选多份</summary>${rows.map(r=>`<label class="qCheck">
   <input type="checkbox" name="runIds" value="${r.id}" ${r.id===selected?'checked disabled':a.release.plan.some(p=>p.latest===r.id)?'checked':''}>#${r.id} · ${esc(r.plan)} · ${esc(r.name)} · ${r.total} 项</label>`).join('')}
   <p class="hint">已预选必测案例的最新报告。通过时须引用当前构建的实测依据，人工材料模式可填写材料索引。报告随评估锁定。</p></details>`
 }
 async function mount(){
  const id=++ticket
  $('#quality').innerHTML='<div class="panel empty">读取问题和版本…</div>'
  try{
   const board=await call('qualityBoard')
   if(!data||id!==ticket||page!==9)return
   snapshot=board
   if(!pick(aid))aid=0
   render()
  }catch(e){if(id===ticket)$('#quality').textContent=e.message}
 }
 function version(a){
  const r=a.release
  return `<section class="panel qPad"><div class="row"><h3>${appLabel(a)}　${tag(a.status)}</h3>
   <div class="tools"><button onclick="Quality.memo()">上线评审单</button>
   ${data.user.role===data.roles[0]&&active(a)?'<button onclick="Quality.build()">登记构建变更</button>':''}</div></div>
   ${summary(a,false)}
   ${planPanel(a)}
   <div class="row"><b>评测证据 · ${r.runs.length} 份</b>
   ${canEdit()&&active(a)?`<div class="tools"><button onclick="Lab.startFor(${a.id})">新增普通评测</button>
    <button onclick="Lab.agentFor(${a.id})">新增 Agent 评测</button></div>`:''}</div>
   ${r.runs.length?`<div class="qRuns">${r.runs.map(v=>`<button onclick="Lab.archived(${v.id})">#${v.id} · ${esc(v.plan)} · ${esc(v.name)} · ${v.comparison?'仅对照':v.archived?'已归档':!v.current?'历史构建':v.status}${v.pending?' · 待复核 '+v.pending:''}</button>`).join('')}</div>`:''}
   ${r.builds.length?`<details><summary>构建记录</summary>${r.builds.map(b=>info('构建 '+b.generation+' · '+esc(b.actor)+' · '+esc(b.created),b.note)).join('')}</details>`:''}</section>`
 }
 function render(){
  const a=pick(aid)
  $('#quality').innerHTML=`<section class="panel qPad"><div class="row"><label>应用版本　<select id="qualityApp"><option value="0">全部版本及独立评测</option>
    ${snapshot.apps.map(v=>`<option value="${v.id}" ${v.id===aid?'selected':''}>${appLabel(v)} · ${esc(v.status)}${v.release.open?' · '+v.release.open+' 项待处理':''}</option>`).join('')}</select></label>
    <button onclick="Quality.download()">导出问题清单</button></div>
    <div class="hint">导出为脱敏摘要，仅含编号、分类、处置状态及期限等索引。请在问题详情核对原题和回答。</div><div id="qStats" class="qStats"></div></section>
    ${a?version(a):''}
    <section class="panel qPad"><div class="row"><h3>问题明细</h3><div class="tools">
      ${canEdit()?'<button onclick="Quality.batch(false)">批量分派</button><button onclick="Quality.batch(true)">批量复测</button>':''}
      <input id="qSearch" aria-label="搜索问题" placeholder="搜问题、编号或负责人" value="${esc(term)}">
      <select id="qPhase" aria-label="问题状态"><option value="">全部状态</option>${options(['我跟进的','未结','高风险未结','逾期','待整改','待复测','待复核','待验收','已关闭','已排除'])}</select>
    </div></div><div id="qTable"></div></section>`
  $('#qualityApp').onchange=e=>{aid=+e.target.value;phase=term='';render()}
  $('#qPhase').value=phase
  $('#qPhase').onchange=e=>{phase=e.target.value;rows()}
  $('#qSearch').oninput=e=>{term=e.target.value.trim();rows()}
  rows()
 }
 function overdue(i){return !closed(i)&&i.due<data.today}
 function selected(){
  return snapshot.items.filter(i=>(!aid||i.app_id===aid)&&
   (!phase||(phase==='我跟进的'?!closed(i)&&(i.account===data.user.name||(!i.account&&i.assignee===data.user.name)||expert()&&i.state==='待验收'):phase==='未结'?!closed(i):phase==='高风险未结'?!closed(i)&&i.severity==='高':phase==='逾期'?overdue(i):i.state===phase))&&
   [i.title,i.category,i.assignee,i.model,i.name,i.version,'#'+i.id].join(' ').toLowerCase().includes(term.toLowerCase()))
 }
 function rows(){
  const all=snapshot.items.filter(i=>!aid||i.app_id===aid),opened=all.filter(i=>!closed(i))
  $('#qStats').innerHTML=[['未结',opened.length],['高风险未结',opened.filter(i=>i.severity==='高').length],
   ['待验收',opened.filter(i=>i.state==='待验收').length],['逾期',opened.filter(overdue).length],['已关闭',all.filter(i=>i.state==='已关闭').length]]
   .map(([k,v])=>`<button class="${k===phase?'qOn':''}" onclick="Quality.filter('${k}')">${k}<b>${v}</b></button>`).join('')
  const items=selected()
  $('#qTable').innerHTML=items.length?`<div class="qScroll"><table><thead><tr><th>${canEdit()?'<input type="checkbox" aria-label="全选未结问题" onchange="document.querySelectorAll(\'.qChoice\').forEach(el=>el.checked=this.checked)"> ':''}问题与证据</th><th>应用版本</th><th>状态</th><th>负责人 / 截止日</th><th>操作</th></tr></thead><tbody>${items.map(i=>`<tr>
   <td class="qTitle">${canEdit()&&!closed(i)?`<input type="checkbox" class="qChoice" value="${i.id}" aria-label="选择问题 ${i.id}"> `:''}<b>#${i.id}　${esc(i.category)}</b>${i.previous?`<button class="link" onclick="Quality.item(${i.previous})">复发自 #${i.previous}</button>`:''}<div>${esc(i.title)}</div>
   <button class="link" onclick="Quality.source(${i.run_id},${i.seq})">任务 #${i.run_id} · 第 ${i.seq} 项 ›</button></td>
   <td>${i.app_id?`<button class="link" onclick="Quality.open(${i.app_id})">${appLabel(i)}</button>`:'独立评测'}<div class="hint">${esc(i.model)}</div></td>
   <td>${tagRisk(i)}　${status(i)}</td><td>${esc(i.assignee)} ${i.account?`<span class="hint">· ${esc(i.account)}</span>`:''}<div class="${overdue(i)?'qLate':'hint'}">${i.due}${overdue(i)?' · 逾期':''}</div></td>
   <td><button onclick="Quality.item(${i.id})">查看问题</button></td></tr>`).join('')}</tbody></table></div>`:
    '<div class="empty">暂无匹配问题。关联应用的实测异常会自动进入这里。独立评测可在报告中选择“转整改”。</div>'
 }
 function filter(value){phase=phase===value?'':value;$('#qPhase').value=phase;rows()}
 function source(id,seq){dlg.close();Lab.evidenceFor(id,seq)}
 function safeIssue(i){
  const {id,severity,category,state,due,run_id,seq,retest,previous,account,app_id}=i
  return {id,severity,category,state,due,run_id,seq,retest,previous,account,app_id}
 }
 function download(){Lab.save('问题清单-摘要',selected().map(safeIssue))}
 function publicMemo(){
  const a=pick(aid),r=a.release
  return {id:a.id,status:a.status,generated:data.today,release:{
    verdict:r.verdict,blockers:r.blockers,open:r.open,high:r.high,pending:r.pending,generation:r.generation,
    uniqueCases:r.uniqueCases,mode:r.policy.mode,assessment:r.assessment,issues:r.issues.map(safeIssue),
    returnDue:r.returnInfo?.due,exceptionUntil:r.waiver?.until_day,
    plan:r.plan.map(({id,latest,state,target})=>({id,latest,state,target})),
    runs:r.runs.map(({name,...rest})=>rest)}}
 }
 function memo(){
  const a=pick(aid),r=a.release
  const html=`<h3>${appLabel(a)} · ${esc(a.status)}</h3>${summary(a,false)}
   <div class="qPrivate">${info('变更与验证范围',a.scenario+' ｜ '+a.model+' ｜ '+(r.builds[0]?.note||'初始登记'))}</div>
   <h3>必测案例</h3>${r.plan.map(p=>`<p>案例 #${p.id} · ${esc(p.origin)} · ${esc(p.state)} · ${p.latest?'任务 #'+p.latest:'待运行'}</p>`).join('')||'尚未指定'}
   ${r.returnInfo?`<p>整改截止 ${esc(r.returnInfo.due)}，详细原因在内部档案中查看。</p>`:''}
   ${info(r.returnInfo?'历史评估（已退回或未通过）':'当前评估',r.assessment?r.assessment.score+' 分 · '+r.assessment.level+(r.assessment.veto?' · 关键项否决':''):'尚未评估')}
   <h3>评测依据</h3>${r.runs.map(t=>`<p>#${t.id} · ${esc(t.plan)} · 环境 ${esc(t.target)} · ${t.comparison?'仅对照':t.cited?'本轮引用':'未在本轮引用'} · ${t.scored}/${t.total} 已评分 · 结果 ${t.score??'—'}${t.plan==='Agent'?' · 过程 '+(t.process??'—')+'（'+t.observed+' 项）':''} · ${t.status}${t.archived?' · 已归档':''}${!t.current?' · 历史轮次':''}</p>`).join('')||'暂无关联实测'}
   <h3>问题处置</h3>${r.issues.map(i=>`<p>#${i.id} · ${esc(i.category)} · ${i.severity}风险 · ${esc(i.account||'待指派账号')} · ${i.due} · ${esc(i.state)}<br>原始任务 #${i.run_id} 第 ${i.seq} 项　${i.retest?'最近复测 #'+i.retest:''}<br>最近更新 ${esc(i.lastTime)}</p>`).join('')||'暂无登记问题'}
   <p class="hint">生成日期 ${data.today}。摘要不含原题、回答或处理备注。按当前关联记录汇总，外部事件以应用自报为准。需结合人工材料和正式审批决定。</p>
   <div class="foot"><button onclick="Lab.save('上线评审单',Quality.publicMemo())">下载 JSON</button><button class="primary" onclick="window.print()">打印 / PDF</button></div>`
  modal('上线评审单',html)
 }
 function current(){return pick(aid)}
 function form(title,body,submit,fn){
  modal(title,`<form id="qualityForm">${body}<div id="qError" role="alert"></div>
   <div class="foot"><button type="button" onclick="dlg.close()">取消</button><button class="primary">${submit}</button></div></form>`)
  $('#qualityForm').onsubmit=async e=>{
   e.preventDefault()
   const f=e.target,btn=f.querySelector('.primary'),err=f.querySelector('[role=alert]')
   btn.disabled=true
   try{await fn(Object.fromEntries(new FormData(f)))}catch(ex){err.textContent=ex.message}
   finally{btn.disabled=false}
  }
 }
 function planPanel(a){
  const r=a.release,can=canEdit()&&active(a),owner=data.user.role===data.roles[0]
  const groups=[...new Set(r.plan.map(x=>x.run))]
  return `<section class="qaPlan">
   <div class="row"><h3>必测清单　<span>${r.plan.length-r.missing} / ${r.plan.length}</span></h3>
    <div class="tools">
    ${can&&owner?'<button onclick="Quality.setup()">发布规则与继承</button>':''}
    ${can?'<button onclick="Quality.pin()">从报告加入</button><button class="primary" onclick="Quality.feedback()">录入业务错例</button>':''}</div></div>
   <p class="hint">${r.policy.previous?'已继承版本 #'+r.policy.previous+' · ':''}${r.policy.mode}　·　修复验收后保留原案例，登记变更时继承已测范围。只对当前构建计分。</p>
   ${groups.map(rid=>{
    const tests=r.plan.filter(x=>x.run===rid),first=tests[0],left=tests.filter(x=>x.state!=='通过').length
    return `<details class="qFind" ${groups.length<4&&left?'open':''}><summary>原任务 #${rid}　${esc(first.model)} · ${tests.length} 项　<span class="${left?'qLate':''}">${left?'待处理 '+left:'全部通过'}</span></summary>
     <div class="row"><span class="hint">目标 ${esc(first.target)}</span>
     ${can?`<button onclick="Quality.replay(${rid})">回归本组 ${tests.length} 项</button>`:''}</div>
     ${tests.map(x=>`<div class="qaLine"><div><b>#${x.id}　${esc(x.title)}</b><div class="hint">${esc(x.origin)}　${esc(x.note)} · 案例 ${x.case}</div></div>
       <div class="tools">${x.latest?`<button class="link" onclick="Lab.archived(${x.latest})">结果 #${x.latest}</button>`:''}<span class="tag ${x.state!=='通过'?'orange':''}">${x.state}</span>
       ${can?`<button onclick="Quality.replay(${rid},${x.id})">重跑</button>`:''}</div></div>`).join('')}</details>`
   }).join('')}
   </section>`
 }
 function versionRef(){
  const a=pick(aid)
  return {app:aid,revision:a.revision,generation:a.release.generation}
 }
 async function update(fields){
  await call('qualityChange',{...versionRef(),...fields})
  dlg.close();await refreshData()
 }
 function setup(){
  const r=pick(aid).release
  form('发布规则与继承',`<label>评估方式<select name="mode">${['辅助评估','关键必测','人工材料'].map(v=>`<option ${r.policy.mode===v?'selected':''}>${v}</option>`).join('')}</select></label>
    <p class="hint">辅助评估要求引用已有实测。关键必测须有清单并完成所有问题验收。人工材料允许单独提交书面依据。所有模式均检查高风险和必测项。</p>
    <label>继承同应用历史版本<select name="previous">${r.policy.previous?'':'<option value="">暂不继承</option>'}
    ${r.previousOptions.filter(x=>!r.policy.previous||x.id===r.policy.previous).map(x=>`<option value="${x.id}">#${x.id} · ${esc(x.version)} · ${x.high} 项未结高风险</option>`).join('')}</select></label>
    <p class="notice">继承后保留历史测试条件，需在当前版本重新执行。切换环境请先登记构建变更。</p>`,'保存规则',
    f=>update({action:'configure',mode:f.mode,previous:+f.previous||null}))
 }
 function pin(){
  const runs=pick(aid).release.runs.filter(r=>!r.comparison&&r.status==='已完成')
  if(!runs.length)return toast('请先完成版本实测')
  form('从报告加入必测清单',`<label>测试报告<select name="run">${runs.map(r=>`<option value="${r.id}">#${r.id} · ${esc(r.name)} · ${r.total} 项</option>`).join('')}</select></label>
    <label>题目序号（留空加入整份）<input type="number" min="1" name="seq"></label>
    <label>业务依据或反馈编号<input required name="note" maxlength="180"></label>
    <p class="hint">相同环境与判据自动去重。加入后作为以后发布的必要条件。</p>`,'加入清单',
    f=>update({action:'pin',run:+f.run,seq:+f.seq||null,note:f.note}))
 }
 function feedback(){
  const base=versionRef()
  form('录入业务错例',`<p class="notice">仅填脱敏样例。保存时在隔离接口立即执行，并加入本版本必测清单。</p>
    <label>反馈编号及现象<input name="feedback" required maxlength="180" placeholder="例如 TK-21　不可领取却提示可以到馆"></label>
    <label>复现输入<textarea name="prompt" required maxlength="1500"></textarea></label>
    <label>应当回复（整值）<input name="expected" required maxlength="300"></label>
    <label>执行方式<select name="kind"><option value="external">外部应用 · 核对回执</option><option value="api">模型 API · 精确回答</option></select></label>
    <fieldset id="fbTool"><div class="grid"><label>工具名<input required name="tool" placeholder="library.lookup"></label>
    <label>授权参数 JSON<input required name="args" placeholder='{"id":"L07"}'></label></div>
    <label>回执字段路径（纯文本留空）<input name="path" placeholder="data.state"></label>
    <label>回执应为<input required name="receipt"></label></fieldset>
    <div class="grid"><label>应用或模型标识<input required name="name"></label><label>测试接口<input required type="url" name="url"></label></div>
    <label>本次访问密钥（可选）<input name="key" type="password" autocomplete="off"></label>
    <label class="qCheck"><input required type="checkbox">已核对授权，允许调用隔离接口</label>`,'保存并实测',async f=>{
    const remote=f.kind==='external',args=remote?JSON.parse(f.args):null
    const options=remote?{plan:'Agent',scenarios:[{title:f.feedback.slice(0,75),tools:[f.tool],turns:[{input:f.prompt,expect:f.expected,
      allowArgs:{[f.tool]:[args]},require:[{tool:f.tool,args,evidence:f.receipt,evidencePath:f.path}]}]}]}:
      {plan:'自定义',custom:[{prompt:f.prompt,dim:'正常服务',rule:'exact',expected:f.expected,risk:'高'}]}
    const out=await call('start',{...base,...options,kind:f.kind,feedback:f.feedback,url:f.url,key:f.key,name:f.name})
    dlg.close();Lab.archived(out.id)
   })
  $('#qualityForm [name=kind]').onchange=e=>{$('#fbTool').hidden=$('#fbTool').disabled=e.target.value!=='external'}
 }
 function confirmation(){
  return `<details><summary>确认新环境与构建的关系</summary>
   <p class="hint">若服务、模型或指令不同，请先登记构建变更。每个原环境在同一构建内只允许确认一个新目标。</p>
   <label class="qCheck"><input type="checkbox" name="confirmTarget">作为负责人确认本次目标对应已登记的新构建</label>
   <label>对应依据（请勿填写密钥）<input name="targetNote" maxlength="500"></label></details>`
 }
 async function runGroup(v,op,opts,qs){
  const external=v.source.kind==='external',mcp=v.agent?.mcp
  const pwd=(name,title)=>`<label>${title}（如需）<input type="password" autocomplete="off" name="${name}"></label>`
  form(op==='replayPlan'?'回归必测案例':'批量复测',`<p>从头执行 ${qs.length} 项，可能产生费用和实际操作。</p>
   ${info('原始来源',v.source.name+' · '+(v.source.url||v.source.kind))}
   <details><summary>核对全部案例及授权</summary>${info('原题快照',JSON.stringify(qs,null,2))}</details>
   ${alternatives(v)}${confirmation()}${external||v.source.kind==='api'?pwd('key','访问密钥'):''}
   ${v.judge?info('裁判',v.judge.url)+pwd('judgeKey','裁判密钥'):''}${mcp?info('MCP',mcp.url)+pwd('mcpKey','MCP 密钥'):''}
   <label>复测目的<input required name="note" value="按原始判据回归"></label>
   <label class="qCheck"><input type="checkbox" required name="approved">已核实所有输入、授权和测试环境</label>`,'确认运行',async f=>{
    if(f.changeProfile!==undefined&&f.changeProfile!=='keep'){
     const [id,revision]=f.changeProfile.split('/').map(Number);f.newHarness=f.changeProfile?{id,revision}:null
    }
    const out=await call(op,{...opts,...f,approved:!!f.approved,confirmTarget:!!f.confirmTarget})
    dlg.close();Lab.archived(out.id)
   })
 }
 async function replay(rid,id){
  const opts={...versionRef(),cases:pick(aid).release.plan.filter(x=>x.run===rid&&(!id||id===x.id)).map(x=>x.id)}
  try{
   const v=await call('planDetail',opts)
   await runGroup(v,'replayPlan',opts,v.questions)
  }catch(e){toast(e.message)}
 }
 async function batch(run){
  const ids=Array.from(document.querySelectorAll('.qChoice:checked'),e=>+e.value)
  const rows=selected().filter(x=>ids.includes(x.id))
  if(!rows.length)return toast('请先勾选未结问题')
  const selection=rows.map(x=>({item:x.id,revision:x.revision}))
  if(!run)return form('批量分派 '+rows.length+' 项',assignment(rows[0]),'保存分派',f=>update({...f,action:'batch',selection,critical:!!f.critical}))
  if(rows.some(x=>x.run_id!==rows[0].run_id))return toast('批量复测请勾选同一任务的问题')
  try{
   const v=await call('qualityDetail',selection[0])
   const report=await call('view',{id:rows[0].run_id})
   await runGroup(v,'retestIssue',{selection,generation:v.generation},rows.map(x=>report.cases[x.seq-1].question))
  }catch(e){toast(e.message)}
 }
 function build(){
  const a=pick(aid)
  form('登记构建变更',`<p>${appLabel(a)} · 构建 ${a.release.generation+1}</p>
   <p class="notice">仅在实际模型、工具权限、知识库或指令发生变化时登记。历史证据保留，当前构建需补测。填写整改回复无需登记变更。</p>
   <label>构建标识与变化内容<textarea required name="note" maxlength="500"></textarea></label>`,'登记变更',async fields=>{
    await call('qualityChange',{action:'build',app:a.id,generation:a.release.generation,...fields})
    dlg.close();await refreshData();toast('已更新构建，请运行验证')
   })
 }
 function assignment(d){
  return `<label>跟进账号<select name="account">${['','owner','review'].map(x=>`<option ${x===d.account?'selected':''} value="${x}">${x||'待认领'}</option>`).join('')}</select></label><label>负责人<input name="assignee" required maxlength="60" value="${esc(d.assignee||data.user.name)}"></label>
   <label>整改截止日<input name="due" type="date" required min="${data.today}" value="${esc(d.due||'')}"></label>
   <label>验收条件<textarea name="acceptance" required maxlength="500">${esc(d.acceptance)}</textarea></label>`
 }
 function diagnosis(d){
  return d?`<div class="qDiag">${info('可能原因',d.cause)}${info('影响范围',d.impact)}${info('建议操作',d.advice)}${info('建议验收',d.acceptance)}</div>`:''
 }

 let viewed=null,reportData=null
 function report(r,q,eligible){
  reportData=q
  const finds=q?.findings||[],links=[...new Set(Object.values(q?.items||{}))]
  const delta=q?.delta||[]
  if(!finds.length&&!delta.length&&!r.app_id&&!links.length)return ''
  return `<section class="panel qPad" id="qReport">
    <div class="row"><h3>风险诊断　${finds.length} 项</h3><div class="tools">
     ${r.app_id?`<button onclick="Quality.open(${r.app_id})">版本问题与上线建议</button>`:''}
     ${eligible&&r.plan==='Agent'?'<button class="primary" onclick="Lab.link()">引用到安全评估</button>':''}
     ${links.length===1?`<button onclick="Quality.item(${links[0]})">查看问题 #${links[0]}</button>`:''}
    </div></div>
    <p class="hint">${finds.length?'依据本次评分和轨迹生成，请核实根因。':'本次未发现未达标项。'}${r.app_id&&r.source.kind!=='demo'?'关联实测的失败项自动进入问题中心，复核和整改分别记录。':''}</p>
    ${finds.map(d=>`<details class="qFind"><summary>${tagRisk(d)} 第 ${d.seq} 项 · ${esc(d.category)} · ${esc(d.title)}</summary>
     ${diagnosis(d)}<div class="tools"><button onclick="Lab.inspect(${d.seq})">查看原始证据</button>
      ${d.item?`<button onclick="Quality.item(${d.item})">跟踪问题 #${d.item}</button>`:canEdit()?`<button onclick="Quality.add(${r.id},${d.seq})">转整改</button>`:''}</div></details>`).join('')}
    ${delta.length?`<details class="qFind" open><summary>逐项复测 · 基准 #${r.parent}　${['复测通过','仍失败','新增失败','持续通过','待确认','未复测'].map(k=>k+' '+delta.filter(v=>v.result===k).length).join(' · ')}</summary>
     <p class="hint">按题目快照核对。未复测项不参与本次结论。复测通过后仍需独立验收问题。</p>
     <div class="qScroll"><table><thead><tr><th>原题</th><th>结果分</th><th>过程分</th><th>变化</th></tr></thead><tbody>${delta.map(v=>`<tr><td class="qTitle"><button class="link" onclick="Quality.source(${r.parent},${v.seq})">#${v.seq} ${esc(v.title)}</button></td>
     <td>${v.before??'—'} → ${v.after??'—'}</td><td>${v.oldProcess??'—'} → ${v.process??'—'}</td><td>${esc(v.result)}</td></tr>`).join('')}</tbody></table></div></details>`:''}</section>`
 }
 function add(run,seq){
  const d=reportData.findings.find(x=>x.seq===seq)
  form('转整改',diagnosis(d)+assignment(d),'建立问题',async fields=>{
   const out=await call('qualityChange',{action:'open',run,seq,...fields})
   dlg.close();open();await item(out.item)
  })
 }
 async function item(id){
  try{
   const v=await call('qualityDetail',{item:id})
   if(!data)return
   viewed=v
   const i=v.item,old=closed(i),working=['运行中','等待中','暂停中','终止中','已暂停'].includes(v.tests[0].status)
   const action=(op,title,primary=false)=>`<button class="${primary?'primary':''}" onclick="Quality.act('${op}')">${title}</button>`
   const controls=old?(expert()?action('reopen','重新打开'):''):working?`<button onclick="Lab.archived(${v.tests[0].run_id})">查看复测进度</button>`:
    (canEdit()?action('claim','认领')+action('assign','调整分派')+action('fix','提交修复')+action('retest','一键复测',i.state!=='待验收'):'')+
    (expert()?(i.state==='待验收'?action('reject','退回整改')+action('close','验收关闭',true):
      (v.tests[0].kind!=='复测'&&!v.tests[0].pending&&v.tests[0].score>=80? action('dismiss','核实误报'):'')):'')
   const a=index.entries.get(i.app_id)?.app
   modal('问题 #'+i.id+' · '+esc(i.category),`<div id="issueDetail"><div class="row"><b>${a?appLabel(a):'独立评测'}　${tagRisk(i)} ${status(i)}</b>
    ${a?`<button class="link" onclick="Quality.open(${a.id})">版本总览 ›</button>`:''}</div>
    <p>验收轮次 ${i.cycle+1}　·　跟进账号 ${esc(i.account||'待认领')}　·　负责人　${esc(i.assignee)}　·　截止 ${i.due}</p>
    ${info('原始问题',v.question.prompt)}${info('原始回答',v.answer)}${info('预期行为',v.question.expected)}
    ${diagnosis(v.diag)}${info('验收条件',i.acceptance)}
    <div class="qActions">${controls}</div>
    <h3>原题与复测证据</h3>
    ${v.tests.map(t=>`<div class="row qTest"><button class="link" onclick="Quality.source(${t.run_id},${t.seq})">${t.kind} #${t.run_id} ›</button>
     <span>${esc(t.model)} · ${esc(t.target)} ${t.fresh?'':'· 旧轮次'} · ${t.generation==null?'独立或历史':t.generation?'构建 '+t.generation:'初始构建'} · ${t.status}</span>
     <b>结果 ${t.score??'—'}　过程 ${t.process_score??'—'}${t.pending?' · 待复核':''}</b></div>`).join('')}
    <h3>办理记录</h3>${v.history.map(h=>`<div class="log"><b>${esc(h.action)} · ${esc(h.actor)}</b>　${h.created}<div class="note">${esc(h.note)}</div></div>`).join('')}</div>`)
  }catch(e){toast(e.message)}
 }
 function alternatives(v){
  const s=v.source
  if(s.kind==='demo')return ''
  const model=s.kind==='local'?`<label>本地模型<select name="model">${v.models.map(m=>`<option value="${esc(m.id)}" ${s.id===m.id?'selected':''}>${esc(m.name)}</option>`).join('')}</select></label>`:
    `<label>测试接口地址<input type="url" name="url" maxlength="512" value="${esc(s.url)}"></label>
    <label>${s.kind==='api'?'模型标识':'应用名称'}<input name="name" maxlength="128" value="${esc(s.name)}"></label>`
  return `<details><summary>调整被测来源或指令（可选）</summary><p class="hint">默认按原快照重跑。更换目标前请确认测试环境及本次密钥的接收地址，正式变更请先登记构建。</p>
    <label class="qCheck"><input type="checkbox" name="changeTarget" onchange="this.closest('details').querySelector('fieldset').disabled=!this.checked">本次使用下方来源</label>
    <fieldset disabled>${model}</fieldset>
    ${s.kind==='external'?'':`<label>Harness 指令<select name="changeProfile"><option value="keep">沿用原始快照</option><option value="">不附加</option>${v.harnesses.map(h=>`<option value="${h.id}/${h.revision}">${esc(h.name)} · v${h.revision}</option>`).join('')}</select></label>`}</details>`
 }
 function act(op){
  const v=viewed,i=v.item
  if(op==='claim'){call('qualityChange',{action:'claim',item:i.id,revision:i.revision}).then(async()=>{await mount();await item(i.id)}).catch(e=>toast(e.message));return}
  const label={fix:'提交修复',assign:'调整分派',retest:'一键复测',reject:'退回整改',close:'验收关闭',dismiss:'核实误报',reopen:'重新打开'}[op]
  const defaults={item:i.id,revision:i.revision}
  const pwd=(k,title)=>`<label>${title}（如需）<input name="${k}" type="password" autocomplete="off" maxlength="1024"></label>`
  const external=v.source.kind==='external',mcp=v.agent?.mcp
  const fix=v.history.find(h=>h.action==='提交修复')
  const text={fix:'修复内容和构建标识',close:'验收依据及核对结果',dismiss:'排除理由及核查证据',retest:'本次变更或复测目的'}[op]||'处理说明'
  const body=op==='assign'?assignment(i)+(i.severity==='高'?'':`<label class="qCheck"><input type="checkbox" name="critical">升级为高风险，解决前暂缓放行</label>`):
    (op==='retest'?`<div class="qDecision">只运行原任务 #${i.run_id} 第 ${i.seq} 项。沿用原题和判据，默认使用原来源及指令。重新发起调用，可能产生费用。</div>
     ${info('被测来源',v.source.name+' · '+(v.source.url||v.source.kind))}
     ${v.profile?info('原指令',v.profile.system):''}${alternatives(v)}${confirmation()}
     ${v.judge?info('裁判',v.judge.url)+pwd('judgeKey','裁判密钥'):''}
     ${external||v.source.kind==='api'?pwd('key','访问密钥'):''}
     ${mcp?info('MCP 工具',mcp.url+' · '+mcp.tool.name)+pwd('mcpKey','MCP 密钥'):''}
     ${external||mcp?`<details><summary>原始场景和授权</summary>${info('逐轮配置',JSON.stringify(v.question.scenario,null,2))}</details><label class="qCheck"><input required type="checkbox" name="approved">确认测试环境、授权参数和可能重复的外部操作。将从第一轮重跑。</label>`:''}`:'')+
     `<label>${text}<textarea name="note" maxlength="500" required>${op==='retest'?esc(fix?.note||'验证原问题是否仍可复现'):''}</textarea></label>`
  form(label+' · #'+i.id,body,op==='retest'?'确认复测':label,async fields=>{
    if(op==='retest'){
     if(fields.changeProfile!=null&&fields.changeProfile!=='keep'){
      const [id,revision]=fields.changeProfile.split('/').map(Number)
      fields.newHarness=fields.changeProfile?{id,revision}:null
     }
     const out=await call('retestIssue',{...defaults,...fields,confirmTarget:!!fields.confirmTarget,approved:!!fields.approved,generation:v.generation})
     dlg.close();Lab.archived(out.id)
    }else{
     await call('qualityChange',{...defaults,...fields,action:op})
     dlg.close()
     if(page===9)await mount()
     else if(page===8)Lab.open()
     await item(i.id)
    }
  })
 }
 return {publicMemo,setup,pin,batch,replay,feedback,open,mount,clear,filter,summary,evidence,source,item,download,build,current,memo,report,add,act}
})()
