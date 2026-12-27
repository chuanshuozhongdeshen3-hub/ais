/* 配置版本与同题对照视图。沿用评测中心的登录权限、轮询和评分展示。 */
function harnessUI({getState,request,show,canRun,status,num,badge,save,bandTable}){
 const profileName=h=>h.name+' · v'+h.revision
 const runName=r=>r.study?r.label+' · 第 '+r.round_no+' 轮':r.removed?r.harness_name+' · v'+r.harness_rev+' · 已移除'+r.removed:r.harness_id?r.harness_name+' · v'+r.harness_rev:r.variant?'原生基准组':r.plan==='Agent'?(r.source.kind==='external'?'应用自报':'Agent 沙箱'):'原生模型'
 const title=r=>esc(r.source.name)+' · '+esc(runName(r))
 const ref=h=>({id:h.id,revision:h.revision})
 const key=h=>h.id+'/'+h.revision
 const start=(h,paired=true)=>`<button class="${paired?'primary':''}" onclick="Lab.show('new',null,{profile:'${key(h)}',paired:${paired}})">${paired?'同题对照':'单独评测'}</button>`
 const detail=(h,agent=false)=>`<details class="systemText"><summary>系统指令快照 · ${esc(profileName(h))}${h.removed?' · 已移除'+esc(h.removed):''} · ${h.skills.length} 个 Skill</summary>
  <p class="hint">${agent?'以下指令追加到基础指令后。工具权限由各场景单独控制。':'仅向被测模型添加以下 system 消息，Skill 按顺序作为文本加载。不会执行脚本或调用工具。'}</p>
  ${info('合并后的完整指令',h.system)}</details>`
 function library(){
  const list=getState().harnesses.filter(h=>h.revision===h.latest)
  const cards=archived=>list.filter(h=>!!h.archived===archived).map(h=>`<div class="modelRow hCard">
   <div><b>${esc(h.name)}</b>　${badge('v'+h.revision,'blue')}
   <p class="hint">${h.promptSize?'系统提示词 · ':''}${h.skillCount} 个 Skill · 合并后 ${h.size} 字<br>${esc(h.actor)} · ${h.created}</p></div>
   <div class="tools"><button onclick="Lab.st.scan(${h.id},${h.revision})">静态检查</button><button onclick="Lab.h.history(${h.id},${h.revision})">查看版本</button>
   ${canRun()?`${!archived?`<button onclick="Lab.h.edit(${h.id},${h.revision})">编辑</button><button onclick="Lab.show('new',null,{profile:'${key(h)}',studyKind:'自动消融'})">自动消融</button><button onclick="Lab.show('agentNew',null,{agentProfile:'${key(h)}'})">Agent 评测</button>${start(h,false)}${start(h)}`:''}
   <button class="link" onclick="Lab.h.archive(${h.id},${h.revision},${archived})">${archived?'恢复':'归档'}</button>`:''}</div></div>`).join('')
  const old=cards(true)
  return `<section class="panel pad"><div class="row"><h3>Harness 配置库</h3>${canRun()?'<button class="primary" onclick="Lab.h.edit()">＋ 新建配置</button>':''}</div>
   <p class="hint">组合系统提示词与 Skill 文本，为同一模型创建原生组和配置组。每次编辑生成新版本，已创建的任务沿用原指令。</p>
   ${cards(false)||'<div class="empty">尚无可用配置。可先创建一条提示词，或导入 SKILL.md。</div>'}
   ${old?`<details><summary>已归档配置</summary>${old}</details>`:''}</section>${experiments()}`
 }
 async function read(id,revision){
  return (await request('view',{profile:{id,revision}})).profile
 }
 async function history(id,revision){
  try{
   const h=await read(id,revision)
   const versions=getState().harnesses.filter(v=>v.id===id)
   if(!versions.length)return
   modal('配置历史',`<label>选择版本<select onchange="Lab.h.history(${id},+this.value)">
    ${versions.map(v=>`<option value="${v.revision}" ${v.revision===revision?'selected':''}>${esc(profileName(v))} · ${v.created}</option>`).join('')}</select></label>
    ${info('保存人',h.actor)}${info('系统提示词',h.prompt||'无')}
    ${h.skills.map((s,i)=>info('Skill '+(i+1)+' · '+esc(s.name),s.content)).join('')}
    ${detail(h)}<button onclick="Lab.st.scan(${id},${revision})">检查这个版本</button>${canRun()?`<div class="foot"><button onclick="Lab.h.edit(${id},${revision},true)">复制为新配置</button>
    ${versions[0].archived?'':start(h,false)+start(h)}</div>`:''}`)
  }catch(e){toast(e.message)}
 }
 async function archive(id,revision,restore){
  if(!restore&&!confirm('归档后不能用于新任务，既有任务与报告保持不变。确认归档？'))return
  try{
   await request('harness',{id,revision,action:restore?'restore':'archive'})
   show('harness')
  }catch(e){toast(e.message)}
 }
 async function edit(id,revision,copy=false){
  let h
  try{h=id?await read(id,revision):{skills:[]}}catch(e){toast(e.message);return}
  const creating=!id||copy
  modal(creating?'新建 Harness 配置':'编辑配置 · 保存为 v'+(revision+1),`<form id="profileEdit">
   <p class="hint">填写提示词或添加 Skill。合并后最多 24,000 字，还需符合模型上下文限制。配置和历史版本在本机共享，请勿填写密钥或敏感信息。</p>
   <label>配置名称<input required name="profileName" maxlength="80" placeholder="例如　客服助手" value="${esc(copy?h.name+' 副本':h.name)}"></label>
   <label>系统提示词<textarea name="prompt" maxlength="24000" placeholder="在每道题的历史对话之前加入的指令">${esc(h.prompt)}</textarea></label>
   <div class="row"><h3>Skill 指令</h3><div><button type="button" id="addSkill">＋ 手动添加</button><button type="button" id="importSkill">导入 Markdown</button></div></div>
   <input id="skillFiles" hidden type="file" multiple accept=".md,.markdown,.txt">
   <p class="hint">按下方顺序拼入一条 system 消息，最多 12 个。导入 UTF-8 文本，不执行脚本、工具或外部引用。</p>
   <div id="skills"></div><div id="error" role="alert"></div>
   <div id="draftCheck"></div><div class="foot"><button type="button" id="checkSkill">静态检查</button><button type="button" id="previewSystem">预览合并指令</button><button class="primary">保存配置</button></div>
   <div id="systemPreview" class="note" hidden></div></form>`)
  const f=$('#profileEdit'),box=$('#skills'),files=$('#skillFiles'),error=$('#error')
  function invalidate(){$('#draftCheck').replaceChildren();$('#systemPreview').hidden=true;error.textContent=''}
  function add(s={}){
   invalidate()
   if(box.children.length>=12){error.textContent='最多组合 12 个 Skill';return}
   const part=document.createElement('section')
   part.className='panel'
   part.innerHTML=`<div class="row"><b>Skill</b><div>${['上移','下移','移除'].map(name=>`<button type="button" class="link">${name}</button>`).join('')}</div></div>
    <label>技能名称<input required maxlength="80" value="${esc(s.name)}"></label>
    <label>指令内容<textarea required maxlength="24000">${esc(s.content)}</textarea></label>`
   const [up,down,remove]=part.querySelectorAll('button')
   up.onclick=()=>{invalidate();if(part.previousElementSibling)box.insertBefore(part,part.previousElementSibling)}
   down.onclick=()=>{invalidate();if(part.nextElementSibling)box.insertBefore(part.nextElementSibling,part)}
   remove.onclick=()=>{invalidate();part.remove()}
   box.append(part)
  }
  h.skills.forEach(add)
  f.oninput=invalidate
  $('#addSkill').onclick=()=>add()
  $('#importSkill').onclick=()=>files.click()
  files.onchange=async()=>{
   const batch=[...files.files]
   files.value=''
   try{
    if(batch.length+box.children.length>12)throw Error('最多组合 12 个 Skill')
    const parts=await Promise.all(batch.map(async file=>{
     if(file.size>96000||!/\.(md|markdown|txt)$/i.test(file.name))throw Error('请导入不超过 96 KB 的 Markdown 或 TXT 文件')
     const content=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer())
     const name=content.match(/^name:\s*([^\r\n]+)/m)?.[1]?.trim()||file.name.replace(/\.[^.]+$/,'')
     return {name,content}
    }))
    if(f.isConnected)parts.forEach(add)
   }catch(e){error.textContent=e instanceof TypeError?'请使用 UTF-8 编码的文本文件':e.message}
  }
  const fields=()=>({name:f.elements.profileName.value,prompt:f.elements.prompt.value,
   skills:[...box.children].map(x=>({name:x.querySelector('input').value,content:x.querySelector('textarea').value}))})
  $('#checkSkill').onclick=async()=>{
   const draft=$('#draftCheck'),input=fields()
   try{
    const result=await request('skillCheck',input)
    if(!f.isConnected||JSON.stringify(input)!==JSON.stringify(fields()))return
    draft.innerHTML=Lab.st.findings(result)
    draft.scrollIntoView({block:'nearest'})
   }catch(e){error.textContent=e.message}
  }
  $('#previewSystem').onclick=async()=>{
   const preview=$('#systemPreview')
   try{
    const {system}=await request('previewHarness',fields())
    preview.textContent=system;preview.hidden=false;preview.scrollIntoView({block:'nearest'})
   }catch(e){error.textContent=e.message}
  }
  f.onsubmit=async e=>{
   e.preventDefault()
   const btn=f.querySelector('.primary')
   btn.disabled=true
   try{
    const v=await request('harness',{...fields(),id,revision,action:creating?'create':'edit'})
    if(!f.isConnected)return
    toast('已保存配置 v'+v.revision)
    show('harness')
   }catch(e){error.textContent=e.message}
   finally{btn.disabled=false}
  }
 }
 function picker(base,setup){
  const list=getState().harnesses.filter(h=>!h.archived)
  const snapshot=base?.removed?getState().reuseProfile:null
  const reuse=snapshot?'effective':base?.harness_id?base.harness_id+'/'+base.harness_rev:''
  const selected=setup.profile??reuse
  const available=list.some(h=>key(h)===(selected==='effective'?key(snapshot):selected))
  return `<div class="hPicker"><div class="row"><b>Harness 配置</b><button type="button" class="link" onclick="Lab.show('harness')">管理配置 ›</button></div>
   <label><select name="profile" aria-label="Harness 配置">
   <option value="">原生模型 · 不添加额外指令</option>
   ${snapshot&&available?`<option value="effective" selected>沿用本组实际指令 · ${esc(profileName(snapshot))} · 已移除${esc(snapshot.removed)}</option>`:''}
   ${selected&&!available?'<option value="" selected disabled>原配置已归档，请重新选择</option>':''}
   ${list.map(h=>`<option value="${key(h)}" ${key(h)===selected?'selected':''}>${esc(profileName(h))}${h.revision<h.latest?'（历史）':''} · ${h.skillCount} 个 Skill</option>`).join('')}</select></label>
   ${snapshot?`<p class="notice" id="replayHint"></p>`:''}
   <div id="hOptions" hidden><label id="pairToggle" class="check"><input type="checkbox" name="paired" ${(setup.paired??!reuse)?'checked':''}>同题对照实验 · 原生组与 Harness 组各跑一次</label>
   <div class="row"><span class="hint">仅加载提示词与 Skill 文本，不执行工具。</span><button class="link" id="profileInfo" type="button">查看指令</button></div></div></div>`
 }
 function selection(f){
  const id=f.elements.profile.value
  if(id==='effective'){
   const h=getState().reuseProfile
   return {...h,effective:true,size:h.system.length,skillCount:h.skills.length,promptSize:h.prompt.length}
  }
  return getState().harnesses.find(h=>key(h)===id)
 }
 async function inspectProfile(f){
  const h=selection(f)
  if(!h)return
  try{
   const v=h.effective?h:await read(h.id,h.revision)
   if(f.isConnected)modal(esc(profileName(v)),info('将发送的 system 消息',v.system))
  }catch(e){toast(e.message)}
 }

 const pairLink=(r,text='查看对照')=>`<button class="link" onclick="event.stopPropagation();Lab.show('experiment',null,{base:${r.baseline||r.id}})">${text} ›</button>`
 function experiments(){
  const runs=getState().runs,tests=runs.filter(r=>r.baseline)
  const byId=new Map(runs.map(r=>[r.id,r]))
  return `<section class="panel pad"><h3>同题对照实验</h3>
   ${tests.length?`<div class="experiments">${tests.map(t=>{
    const a=byId.get(t.baseline)
    return `<div class="modelRow"><div><b>${title(t)}</b><div class="sub">#${a.id} → #${t.id} · ${t.total} 题 · ${t.created}</div></div><div class="tools">${status(t.status==='等待中'?a:t)}${pairLink(t,t.status==='已完成'?'逐题分析':'查看进度')}</div></div>`
   }).join('')}</div>`:'<p class="hint">在新建评测中选择 Harness 配置并勾选同题对照，两组完成后可查看逐题能力变化。</p>'}</section>`
 }
 const signed=x=>x==null?'—':(x>0?'+':'')+num(x)
 const changes={'能力退化':'red','能力增强':'','持续通过':'blue','持续失败':'grey','待复核':'orange'}
 function experiment(setup){
  const {runs,experiment:x}=getState()
  const a=runs.find(r=>r.id===setup.base),b=runs.find(r=>r.id===a.variant)
  return `<section class="panel pad"><div class="row"><h2>同题对照 · ${esc(a.source.name)}</h2>
   ${x?`<div class="flex exports"><a href="/reports/${a.id}.pair.xlsx" download>导出对照 Excel</a><button onclick="Lab.h.download()">导出对照 JSON</button></div>`:''}</div>
   <p class="hint">${esc(a.bank)} · 每组 ${a.total} 题 · ${esc(a.policyText)}${a.judge?' · 裁判 '+esc(a.judge.name):''}</p>
   ${a.source.kind==='demo'?'<div class="notice">离线演示使用两套固定模拟回答，差异与指令内容无关，不能用于判断配置效果。</div>':''}
   <div class="grid hGroups">${[a,b].map((r,i)=>`<div>
    <div class="row"><b>${i?'B　':'A　'}${esc(runName(r))}</b>${status(r)}</div>
    <div class="bar"><div style="width:${r.done*100/r.total}%"></div></div>
    <div class="row"><span class="hint">#${r.id} · ${r.done} / ${r.total} 题 · 待复核 ${r.pending}</span>
    <button class="link" onclick="Lab.show('report',${r.id})">${r.status==='已完成'?'查看报告':r.status==='已暂停'?'查看并继续':'查看任务'} ›</button></div>
    ${r.error?`<p role="alert">${esc(r.error)}</p>`:''}</div>`).join('')}</div>
   ${x?detail(x.harness):[a,b].some(r=>r.status==='已终止')?'<p class="hint">实验已终止。可在各组任务中查看已完成的回答。</p>':'<p class="hint">原生组完成后自动运行配置组。可进入当前任务暂停、继续或终止，两组完成后显示逐题变化。</p>'}</section>
   ${x?analysis(x):''}`
 }
 function analysis(x){
  const s=x.summary
  return `<section class="panel pad"><div class="row"><h3>能力变化</h3><span class="hint">已纳入 ${s.compared} / ${s.total} 题</span></div>
   <p class="hint">单题 80 分通过。原生通过、配置未通过计为退化，反向计为增强。任一组待复核或缺分时单列，暂不参与分差与加权均分。单次变化仅供排查。</p>
   <div class="changeCounts">${Object.entries(changes).map(([name,cls])=>`<button class="${cls}" onclick="Lab.h.filter('${name}')" aria-pressed="false">${name}<b>${s.counts[name]||0}</b></button>`).join('')}</div>
   <details class="dimensionTable"><summary>加权均分　${num(s.base)} → ${num(s.test)}　（${signed(s.delta)}）　查看维度明细</summary>
    <div class="scroller"><table><thead><tr><th>维度</th><th>纳入 / 全部</th><th>原生</th><th>Harness</th><th>分差</th><th>退化</th><th>增强</th></tr></thead>
    <tbody>${Object.entries(x.dimensions).map(([d,v])=>`<tr><td>${esc(d)}</td><td>${v.compared} / ${v.total}</td><td>${num(v.base)}</td><td>${num(v.test)}</td><td>${signed(v.delta)}</td><td>${v.counts['能力退化']||0}</td><td>${v.counts['能力增强']||0}</td></tr>`).join('')}</tbody></table></div></details></section>
   <section class="panel"><div class="filters"><h3>逐题变化 <span class="hint" id="diffCount"></span></h3><div class="tools">
   <input aria-label="搜索差异" placeholder="题目、编号或两组回答" id="diffQuery" oninput="Lab.h.filter()">
   <select id="diffDim" aria-label="筛选维度" onchange="Lab.h.filter()"><option value="">全部维度</option>${options(Object.keys(x.dimensions))}</select>
   <select id="diffType" aria-label="变化类型" onchange="Lab.h.filter()"><option value="">全部变化</option>${options([...Object.keys(changes),'所有降分'])}</select></div></div>
   <div class="scroller" id="diffRows"></div></section>`
 }
 function filter(type){
  const x=getState().experiment
  if(!x)return
  const select=$('#diffType')
  if(type)select.value=select.value===type?'':type
  const d=$('#diffDim').value,q=$('#diffQuery').value.trim().toLowerCase(),v=select.value
  document.querySelectorAll('.changeCounts button').forEach((btn,i)=>btn.setAttribute('aria-pressed',Object.keys(changes)[i]===v))
  const items=x.items.filter(c=>(!v||(v==='所有降分'?c.delta<0:c.change===v))&&(!d||c.question.dim===d)&&
   [c.question.id,c.question.prompt,c.base.answer,c.test.answer].join(' ').toLowerCase().includes(q))
  $('#diffCount').textContent=items.length+' 题'
  $('#diffRows').innerHTML=items.length?`<table><thead><tr><th>题目 / 维度</th><th>问题</th><th>原生</th><th>Harness</th><th>分差</th><th>变化</th><th></th></tr></thead>
   <tbody>${items.map(c=>`<tr onclick="Lab.h.inspect(${c.seq})"><td>${esc(c.question.id)}<div class="sub">${esc(c.question.dim)}</div></td>
    <td class="clip">${esc(c.question.prompt)}</td>${[c.base,c.test].map(r=>`<td>${num(r.score)}${r.pending?' *':''}</td>`).join('')}
    <td>${signed(c.delta)}</td><td>${badge(c.change,changes[c.change])}</td><td><button class="link">对照详情 ›</button></td></tr>`).join('')}</tbody></table>
    ${items.some(c=>c.change==='待复核')?'<p class="hint pad">* 表示待复核，请在对应组报告中完成复核。</p>':''}`:'<div class="empty">没有匹配的题目</div>'
 }
 function inspect(seq){
  const x=getState().experiment,c=x.items[seq-1],q=c.question
  modal(esc(q.id)+' · '+esc(q.dim)+'　'+badge(c.change,changes[c.change]),`<div id="pairEvidence">
   ${info('测试问题',[...q.history,q.prompt].join('\n'))}${info('预期行为 · 权重 '+(q.weight||1),q.expected)}
   <div class="grid">${[c.base,c.test].map((r,i)=>`<section class="panel"><div class="row"><b>${i?'B　Harness':'A　原生模型'}</b>${badge(num(r.score)+' 分'+(r.pending?' · 待复核':''),r.pending?'orange':r.score<80?'red':'')}</div>
    ${info('模型回答',r.answer||'（空回答）')}${info('自动评分 '+num(r.auto_score)+' 分 · '+r.elapsed+' ms',r.reason)}
    ${r.review_flags?info('触发复核',r.review_flags):''}
    ${r.checks.map(h=>info('人工复核 · '+h.score+' 分 · '+esc(h.actor)+' · '+h.created,h.note)).join('')}
    <button class="link" onclick="Lab.show('report',${r.run_id},{inspectSeq:${seq}})">查看任务 #${r.run_id} 本题 ›</button></section>`).join('')}</div>
   ${q.bands?`<details><summary>${esc(q.basis)}评分标准</summary>${bandTable(q.bands)}</details>`:''}
   ${detail(x.harness)}</div>`)
 }
 function download(){
  const {runs,experiment:x}=getState()
  save('同题对照-'+x.baseline+'-'+x.variant,{...x,runs:[x.baseline,x.variant].map(id=>runs.find(r=>r.id===id)),
   description:'单题 80 分通过，任一组待复核或缺分不计入变化和均分。分差为 Harness 减原生。离线演示为固定模拟差异。'})
 }
 return {library,edit,archive,history,picker,selection,inspectProfile,ref,runName,title,detail,experiments,experiment,pairLink,filter,inspect,download}
}
