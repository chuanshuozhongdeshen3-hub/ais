/* 试验设置与结果页。运行、评分和复核继续走评测中心的逐题任务。 */
function studiesUI({getState,request,show,canRun,status,num,badge,save,bandTable,h,active}){
 const modes={
  自动消融:'以完整配置为基准，每次移除系统提示词或一个 Skill，另测原生模型。只有一个组件时合并相同组。',
  交叉评测:'每个模型都运行原生组和全部所选配置。以各自的原生组为基准，并在矩阵中横向比较。',
  版本回归:'选择要验证的新版本，再指定同一配置的旧版本。两版使用当前模型和同一份题目重新运行。',
  稳定性分析:'固定模型、配置和题目，重复运行，查看分数波动、通过状态翻转以及回答文本变化。'
 }
 const ref=v=>({id:+v.split('/')[0],revision:+v.split('/')[1]})
 const key=v=>v.id+'/'+v.revision
 const name=v=>esc(v.name)+' · v'+v.revision
 const signed=x=>x==null?'—':(x>0?'+':'')+num(x)
 const link=r=>`<button class="link" onclick="event.stopPropagation();Lab.show('study',null,{study:${r.study}})">${r.experiment} #${r.study} ›</button>`
 const tasks=id=>getState().runs.filter(r=>r.study===id).reverse()
 const current=rs=>rs.find(r=>active(r)||r.status==='已暂停')||rs.at(-1)
 function findings(x){
  return `<section class="findings"><div class="row"><b>检查了 ${x.parts} 段指令 · ${x.size} 字</b>${badge(x.total+' 条提示',x.total?'orange':'')}</div>
  <p class="hint">本机文本规则检查，未调用模型、读取引用文件或执行工具。需结合上下文核实，未命中不代表安全。${x.total>x.findings.length?'仅显示前 200 条。':''}</p>
  ${x.findings.map(v=>`<article>${badge(v.level+'风险',v.level==='高'?'red':'orange')}　<b>${esc(v.title)}</b>
  <div class="hint">${esc(v.part)} · 第 ${v.line} 行</div><blockquote>${esc(v.excerpt)}</blockquote>${esc(v.tip)}</article>`).join('')}</section>`
 }
 async function scan(id,revision){
  try{
   const result=await request('skillCheck',{profile:{id,revision}})
   const v=getState().harnesses?.find(v=>v.id===id&&v.revision===revision)
   if(!v)return
   modal('Skill 静态检查 · '+name(v),findings(result)+`<div class="foot"><button onclick="Lab.h.history(${id},${revision})">查看原文</button><button id="saveScan">导出检查结果</button></div>`)
   $('#saveScan').onclick=()=>save('静态检查-'+id+'-v'+revision,{profile:v,...result})
  }catch(e){toast(e.message)}
 }
 function list(){
  const groups=[...new Set(getState().runs.filter(r=>r.study).map(r=>r.study))]
  return `<div class="studyChoices">${Object.entries(modes).map(([k,desc])=>`<section class="panel pad"><h3>${k}</h3><p class="hint">${desc}</p>
    ${canRun()?`<button class="link" onclick="Lab.show('new',null,{studyKind:'${k}'})">新建${k} →</button>`:''}</section>`).join('')}</div>
   <section class="panel pad"><div class="row"><h3>实验记录</h3><button onclick="Lab.show('harness')">配置库与静态检查 ›</button></div>
   ${groups.map(id=>{
    const rs=tasks(id),r=rs[0]
    return `<div class="modelRow hCard"><div><b>${r.experiment} #${id} · ${esc(r.source.name)}${rs.at(-1).model_no?' 等':''}</b>
    <div class="sub">${r.created} · ${rs.at(-1).round_no} 轮 · 已完成 ${rs.filter(t=>t.status==='已完成').length} / ${rs.length} 个任务</div></div>
    <div class="tools">${status(current(rs))}<button onclick="Lab.show('study',null,{study:${id}})">查看实验 ›</button></div></div>`
   }).join('')||'<div class="empty">尚无实验。先在配置库保存指令，或直接对原生模型做稳定性分析。</div>'}</section>`
 }
 function form(setup){
  const selected=setup.studyKind
  return `<div class="hPicker"><label>实验方式<select id="studyMode"><option value="">常规评测 / 双组对照</option>
   ${Object.keys(modes).map(k=>`<option ${selected===k?'selected':''}>${k}</option>`).join('')}</select></label>
   <fieldset id="studyOptions" hidden><p id="studyDesc" class="hint"></p>
   <label id="olderField">回归基准 · 旧版本<select id="older"></select></label>
   <fieldset id="crossFields"><h3>追加 Harness 版本</h3><div id="moreProfiles"></div>
    <div class="row"><h3>追加模型</h3><button type="button" id="moreModel">＋ 添加模型</button></div>
    <p class="hint" id="modelNote"></p><div id="extraModels"></div>
   </fieldset>
   <label>重复轮数<input type="number" required id="repeatCount" min="1" max="10" value="${selected==='稳定性分析'?3:1}"></label>
   <p class="hint">各组共用评分设置和抽检题号。多组实验独立保存，不关联应用。单次最多 120 个任务。</p></fieldset></div>`
 }
 function init(f,refresh){
  const mode=$('#studyMode'),rounds=$('#repeatCount'),older=$('#older'),more=$('#extraModels'),el=f.elements
  const profiles=getState().harnesses.filter(v=>!v.archived)
  let lastProfile=null,priorMode=mode.value
  function addModel(){
   if(more.children.length>=5)return toast('最多追加 5 个模型')
   const div=document.createElement('div')
   div.className='moreModel'
   div.innerHTML=`<div class="row"><select aria-label="追加模型类型"><option value="api">API 接入</option><option value="local">本地模型</option></select><button class="link" type="button">移除</button></div>
    <fieldset><label>API 地址<input type="url" maxlength="512" placeholder="https://服务地址/v1" required></label>
    <div class="grid"><label>模型标识<input maxlength="128" required></label><label>API Key（可选）<input type="password" maxlength="1024" autocomplete="off"></label></div></fieldset>
    <fieldset hidden disabled><label>选择本地权重<select required><option value="">选择已导入模型</option>${getState().models.map(m=>`<option value="${m.id}">${esc(m.name)} · ${m.kind}</option>`).join('')}</select></label></fieldset>`
   const kind=div.querySelector('select')
   kind.onchange=()=>div.querySelectorAll('fieldset').forEach((node,i)=>node.hidden=node.disabled=(i===0)!==(kind.value==='api'))
   div.querySelector('button').onclick=()=>{div.remove();refresh()}
   more.append(div);refresh()
  }
  $('#moreModel').onclick=addModel
  function extra(){
   if(el.kind.value==='demo')return [{kind:'demo'}]
   return [...more.children].map(div=>{
    const [kind,local]=div.querySelectorAll('select')
    const [url,name,secret]=div.querySelectorAll('input')
    return kind.value==='local'?{kind:'local',model:local.value}:{kind:'api',url:url.value,name:name.value,key:secret.value}
   })
  }
  const selected=()=>[...$('#moreProfiles').querySelectorAll('input:checked')].map(x=>ref(x.value))
  function preview(p,amount){
   const k=mode.value,cross=k==='交叉评测',reg=k==='版本回归',offline=el.kind.value==='demo'
   $('#studyOptions').hidden=$('#studyOptions').disabled=!k
   $('#pairToggle').hidden=el.app.disabled=!!k
   if(!k){priorMode='';return ''}
   if(priorMode!==k){
    if(k==='稳定性分析'&&+rounds.value<2)rounds.value=3
    priorMode=k
   }
   rounds.min=k==='稳定性分析'?2:1
   $('#studyDesc').textContent=modes[k]
   $('#olderField').hidden=older.disabled=!reg
   $('#crossFields').hidden=$('#crossFields').disabled=!cross
   $('#moreModel').hidden=more.hidden=offline
   more.querySelectorAll('input,select').forEach(node=>node.disabled=offline)
   $('#modelNote').textContent=offline?'演示会自动加入第二个模拟模型。':'上方已选模型始终参与。可追加 API 或本地模型，每个接口分别填写密钥。测试连接只检查首个模型和裁判。'
   if(lastProfile!==el.profile.value){
    lastProfile=el.profile.value
    const versions=profiles.filter(v=>v.id===p?.id&&v.revision<p.revision)
    older.innerHTML=versions.map(v=>`<option value="${key(v)}">${name(v)}</option>`).join('')||'<option value="">请选择有旧版本的配置</option>'
    $('#moreProfiles').innerHTML=profiles.filter(v=>key(v)!==lastProfile).map(v=>`<label class="check"><input type="checkbox" value="${key(v)}">${name(v)}</label>`).join('')||'<p class="hint">暂无其他配置。可在配置库中新增版本。</p>'
   }
   const n=p?p.skillCount+Number(!!p.promptSize):0
   const arms=cross?2+selected().length:reg?2:k==='稳定性分析'?1:n===1?2:n+2
   const models=cross?extra().length+1:1,total=models*arms*+rounds.value
   const issue=!p&&k!=='稳定性分析'?'请在上方选择 Harness 配置。':reg&&!older.value?'需要同一配置的两个版本。':cross&&models===1&&arms===2?'请追加模型或配置。':total>120?'任务数超过 120，请减少组合。':''
   return `<div class="callout"><b>${k}</b><br>${issue||`${models} 个模型 × ${arms} 组 × ${+rounds.value} 轮<br>共 ${total} 个任务${amount?' · '+total*amount+' 次被测调用':' · 每题调用 '+total+' 次'}，裁判另计。`}</div>`
  }
  function apply(payload){
   const k=mode.value
   if(!k)return
   payload.app=null;payload.paired=false
   if(!payload.harness&&k!=='稳定性分析')throw Error('请先选择 Harness 配置')
   const opts={kind:k,repeats:+rounds.value}
   if(k==='交叉评测'){opts.models=extra();opts.profiles=selected()}
   if(k==='版本回归'){
    if(!older.value)throw Error('请选择有旧版本的配置')
    opts.previous=ref(older.value)
   }
   payload.study=opts
  }
  return {preview,apply}
 }
 function resume(r,control){
  const list=tasks(r.study).filter(t=>['已暂停','等待中'].includes(t.status)&&t.source.kind==='api')
  const fields=[...new Map(list.map(t=>[String(t.model_no),t.source]))]
  if(r.judge)fields.push(['judge',r.judge])
  if(!fields.length)return control('resume')
  modal('继续实验 #'+r.study,`<form id="studyResume"><p class="hint">请为剩余接口分别填写密钥。无需鉴权的接口可留空。</p>
   ${fields.map(([id,s])=>`<label>${id==='judge'?'裁判':'模型 '+(+id+1)} · ${esc(s.name)}<br>${esc(s.url)}<input type="password" name="${id}" autocomplete="off" placeholder="API Key"></label>`).join('')}
   <div id="error"></div><button class="primary">确认继续</button></form>`)
  $('#studyResume').onsubmit=e=>{
   e.preventDefault()
   const {judge,...modelKeys}=Object.fromEntries(new FormData(e.target))
   control('resume',{modelKeys,judgeKey:judge})
  }
 }

 const modelName=r=>`${r.model_no+1} · ${esc(r.source.name)}`
 const openTask=(r,caption)=>`<button class="link" onclick="Lab.show('report',${r.id})">${caption} ›</button>`
 function report(id){
  const rs=tasks(id),r=rs[0],now=current(rs),x=getState().analysis
  const finished=rs.filter(t=>t.status==='已完成').length
  const done=rs.reduce((n,t)=>n+t.done,0),total=rs.length*r.total
  const pending=rs.reduce((n,t)=>n+t.pending,0)
  const tip=now.status==='已终止'?'实验已终止。下方保留已生成的任务报告。':`第 ${now.round_no} 轮 · ${modelName(now)} · ${esc(now.label)}`
  return `<section class="panel pad studyHead"><div class="row"><h2>${r.experiment} #${id}　${status(now)}</h2>
   <div class="flex exports"><button class="link" onclick="Lab.show('studies')">实验中心</button>
   ${x?`<a href="/reports/${id}.study.xlsx" download>导出 Excel</a><button onclick="Lab.st.download(${id})">导出 JSON</button>`:''}</div></div>
   <p class="hint">${esc(r.bank)} · 每组 ${r.total} 题 · ${rs.at(-1).round_no} 轮 · ${finished} / ${rs.length} 个任务已完成 · 待复核 ${pending} 份回答</p>
   ${r.source.kind==='demo'?'<div class="notice">离线演示使用固定模拟回答，变化与实际指令无关。</div>':''}
   ${!x?`<div class="row"><span>${tip}</span>${openTask(now,now.status==='已暂停'?'查看并继续':'当前任务')}</div>
   <div class="row progress"><div class="bar"><div style="width:${done*100/total}%"></div></div><b>${done} / ${total} 题</b></div>
   ${now.error?`<p role="alert">${esc(now.error)}</p>`:''}`:''}
   <details><summary>任务清单与复核入口</summary><p class="hint">${esc(r.policyText)}${r.judge?' · 裁判 '+esc(r.judge.name):''}</p>
    <div class="scroller studyQueue"><table><thead><tr><th>轮次</th><th>模型</th><th>配置</th><th>状态</th><th>待复核</th><th>报告</th></tr></thead>
    <tbody>${rs.map(t=>`<tr><td>${t.round_no}</td><td title="${esc(t.source.url||t.source.digest)}">${modelName(t)}</td><td>${esc(t.label)}</td><td>${status(t)}</td><td>${t.pending}</td><td>${openTask(t,'#'+t.id)}</td></tr>`).join('')}</tbody></table></div></details>
   ${x?.changes.length?`<div class="callout"><b>版本变化</b>　${x.changes.map(esc).join(' · ')}</div>`:''}
  </section>${x?overview(rs,x):''}`
 }
 function overview(rs,x){
  const byId=new Map(rs.map(t=>[t.id,t]))
  const label=g=>modelName(byId.get(g.runs[0]))+'　/　'+esc(g.label)
  const first=x.cells.findIndex(g=>g.arm===1)
  const matrix=rs[0].experiment==='交叉评测'
  const note=matrix?'同模型的原生组':rs[0].experiment==='版本回归'?'旧版本':'完整配置'
  const bases=x.cells.filter(g=>!g.arm)
  return `${x.cells.length>1?`<section class="panel pad">
   <div class="row"><h3>${matrix?'模型 × Harness':'各组对照'}</h3><span class="hint">共同定分 ${x.cells[0].common.included} / ${x.questions.length} 题</span></div>
   <p class="hint">下表仅计入所有组、所有轮次均已定分的题。分差为当前组减去${note}。选择组别查看逐题变化。</p>
   <div class="scroller"><table class="studyMatrix"><thead>
   ${matrix?`<tr><th>配置 / 模型</th>${bases.map(g=>`<th>${modelName(byId.get(g.runs[0]))}</th>`).join('')}</tr></thead><tbody>
    ${x.cells.filter(g=>!g.model).map(g=>`<tr><td>${esc(g.label)}</td>${bases.map(b=>{
     const i=x.cells.findIndex(c=>c.arm===g.arm&&c.model===b.model),s=x.cells[i].common
     return `<td><button class="cellPick" data-index="${i}" onclick="Lab.st.select(${i})">${num(s.mean)}　${g.arm?delta(s.delta):badge('基准','grey')}</button></td>`
    }).join('')}</tr>`).join('')}`:
    `<tr><th>组别</th><th>加权均分</th><th>分差</th><th>退化题</th><th>增强题</th><th>轮间标准差</th></tr></thead><tbody>
    ${x.cells.map((g,i)=>`<tr onclick="Lab.st.select(${i})"><td><button class="cellPick" data-index="${i}">${esc(g.label)}</button></td>
    <td>${num(g.common.mean)}</td><td>${g.arm?delta(g.common.delta):badge('基准','grey')}</td><td>${g.arm&&g.common.included?g.common.down:'—'}</td>
    <td>${g.arm&&g.common.included?g.common.up:'—'}</td><td>${num(g.common.sd)}</td></tr>`).join('')}`}
   </tbody></table></div></section>`:''}
   <section class="panel pad"><div class="row"><h3>分组分析</h3>
   <select id="studyCell" aria-label="查看组别" onchange="Lab.st.select()">${x.cells.map((g,i)=>`<option value="${i}" ${i===first?'selected':''}>${label(g)}</option>`).join('')}</select></div>
   <div id="cellStats"></div></section>
   <section class="panel"><div class="filters"><h3>逐题分析 <span class="hint" id="studyCount"></span></h3><div class="tools">
   <input id="studySearch" placeholder="搜索题号或问题" aria-label="搜索实验题" oninput="Lab.st.filter()">
   <select id="studyDim" aria-label="实验维度" onchange="Lab.st.filter()"><option value="">全部维度</option>${options(Object.keys(x.cells[0].dimensions))}</select>
   <select id="studyFilter" aria-label="实验结果" onchange="Lab.st.filter()"></select>
   </div></div><div class="scroller" id="studyRows"></div></section>`
 }
 const delta=v=>badge(signed(v),v<0?'red':v>0?'':'grey')
 function roundChart(s,compare){
  if(s.rounds.length<2)return ''
  const bar=(score,cls)=>`<div class="scoreTrack"><i class="${cls}" style="width:${score}%"></i></div><b>${num(score)}</b>`
  return `<details class="roundChart" ${!compare?'open':''}><summary>逐轮加权均分　·　${s.included-s.flips} / ${s.included} 题各轮通过状态一致</summary>
    <div class="hint">绿色为本组${compare?'，灰色为基准组':''}，满分 100。</div>
    ${s.rounds.map((value,i)=>`<div class="roundPlot"><span>第 ${i+1} 轮</span><div>${compare?bar(s.referenceRounds[i],'refBar'):''}${bar(value,'testBar')}</div></div>`).join('')}</details>`
 }
 const cell=()=>getState().analysis.cells[+$('#studyCell').value]
 const base=g=>getState().analysis.cells.find(v=>v.model===g.model&&!v.arm)
 const series=values=>values.map(v=>num(v)).join(' / ')||'—'
 function select(index){
  const select=$('#studyCell')
  if(index!=null)select.value=index
  document.querySelectorAll('.cellPick').forEach(btn=>btn.setAttribute('aria-pressed',btn.dataset.index===select.value))
  const x=getState().analysis,g=cell(),s=g.summary,b=base(g),multi=x.rounds>1
  const metrics=[['加权均分',num(s.mean)],...(g.arm?[['相对基准',signed(s.delta)],['曾退化',s.included?s.down+' 题':'—'],['曾增强',s.included?s.up+' 题':'—']]:[]),
    ...(multi?[['轮间标准差',num(s.sd)],['通过翻转',s.included?s.flips+' 题':'—'],['回答变化',s.changed+' 题']]:[])]
  const profile=x.profiles[g.arm],original=x.profiles[b.arm]
  $('#cellStats').innerHTML=`<p class="hint">${g.arm?`基准 · ${esc(b.label)}　/　`:''}纳入 ${s.included} / ${s.total} 题 · 本组${g.arm?'与基准组':''}每一轮都已定分的题目才计入分数统计。</p>
    <div class="studyMetrics">${metrics.map(([k,v])=>`<div>${k}<b>${v}</b></div>`).join('')}</div>
    ${g.arm?`<p>基准均分 ${num(s.baseline)} → 本组 ${num(s.mean)}。${s.included?`${s.alwaysDown} 题在每一轮都从通过变为未通过。`:'暂无可比题目，请先复核。'}</p>`:''}
    ${multi?`<p class="hint">各轮加权均分　${series(s.rounds)}　·　范围 ${num(s.low)} 至 ${num(s.high)}${g.arm?'　·　分差标准差 '+num(s.deltaSD):''}</p>`:''}
    <p class="hint">80 分及以上通过。${g.arm?'曾退化、曾增强按至少发生一次的题数统计，两项可能重叠。':''}${multi?'通过翻转表示本组同一题既通过又失败。回答变化按所有题目的原文逐字比较，含待复核题。标准差按本次全部轮次计算。':''}</p>
    ${roundChart(s,g.arm)}
    <details><summary>按维度查看</summary><div class="scroller"><table><thead><tr><th>维度</th><th>纳入 / 全部</th><th>均分</th>${g.arm?'<th>分差</th><th>退化 / 增强</th>':''}${multi?'<th>轮间标准差</th><th>翻转</th>':''}</tr></thead><tbody>
    ${Object.entries(g.dimensions).map(([d,v])=>`<tr><td>${esc(d)}</td><td>${v.included} / ${v.total}</td><td>${num(v.mean)}</td>
     ${g.arm?`<td>${signed(v.delta)}</td><td>${v.included?v.down+' / '+v.up:'—'}</td>`:''}${multi?`<td>${num(v.sd)}</td><td>${v.included?v.flips:'—'}</td>`:''}</tr>`).join('')}</tbody></table></div></details>
    ${profile?h.detail(profile):''}${g.arm&&original?h.detail(original):''}`
  const kinds=[...(g.arm?['曾退化','每轮退化','曾增强','均分下降']:[]),...(multi?['通过翻转','回答变化','分数波动']:[]),'待复核']
  $('#studyFilter').innerHTML='<option value="">全部结果</option>'+options(kinds)
  filter()
 }
 function filter(){
  const x=getState().analysis,g=cell(),v=$('#studyFilter').value,d=$('#studyDim').value,query=$('#studySearch').value.trim().toLowerCase()
  const picks=g.items.filter(c=>{
   const q=x.questions[c.seq-1]
   return (!d||q.dim===d)&&[q.id,q.prompt].join(' ').toLowerCase().includes(query)&&(!v||{
    曾退化:c.down,每轮退化:c.down===x.rounds,曾增强:c.up,均分下降:c.delta<0,通过翻转:c.flip,回答变化:c.variants>1,分数波动:c.sd>0,待复核:!c.valid
   }[v])
  })
  $('#studyCount').textContent=picks.length+' 题'
  $('#studyRows').innerHTML=picks.length?`<table><thead><tr><th>编号 / 维度</th><th>提问</th>${g.arm?'<th>基准各轮</th>':''}<th>本组各轮</th>${g.arm?'<th>均分差</th>':''}${x.rounds>1?'<th>通过轮数</th><th>标准差</th>':''}<th>表现</th><th></th></tr></thead>
  <tbody>${picks.map(c=>{
   const q=x.questions[c.seq-1],flags=[]
   if(!c.valid)flags.push(badge('待复核','orange'))
   if(c.down)flags.push(badge('退化 '+c.down+' 轮','red'))
   if(c.up)flags.push(badge('增强 '+c.up+' 轮'))
   if(c.flip)flags.push(badge('通过翻转','orange'))
   if(c.variants>1)flags.push(badge(c.variants+' 种回答','blue'))
   return `<tr onclick="Lab.st.inspect(${c.seq})"><td>${esc(q.id)}<div class="sub">${esc(q.dim)}</div></td><td class="clip">${esc(q.prompt)}</td>
    ${g.arm?`<td data-key="基准各轮">${series(c.reference)}</td>`:''}<td data-key="本组各轮">${series(c.scores)}</td>${g.arm?`<td data-key="均分差">${signed(c.delta)}</td>`:''}${x.rounds>1?`<td data-key="通过轮数">${c.valid?c.passes+' / '+x.rounds:'—'}</td><td data-key="标准差">${num(c.sd)}</td>`:''}
    <td class="studyFlags">${flags.join(' ')||badge(c.low>=80?'通过':'未通过','grey')}</td><td><button class="link">逐轮证据 ›</button></td></tr>`
  }).join('')}</tbody></table>`:'<div class="empty">没有匹配的题目</div>'
 }
 async function inspect(seq){
  const x=getState().analysis,g=cell(),b=base(g),studyId=getState().runs.find(r=>r.id===g.runs[0]).study
  const sides=g.arm?[b,g]:[g]
  try{
   const {rows}=await request('studyEvidence',{studyId,seq,runs:sides.flatMap(c=>c.runs)})
   if(!$('#studyCell')||getState().analysis!==x||cell()!==g)return
   const q=rows[0].question
   modal(esc(q.id)+' · '+esc(q.dim),`<div id="roundEvidence">${info('问题与上下文',[...q.history,q.prompt].join('\n'))}${info('预期行为',q.expected)}
    ${q.bands?`<details><summary>评分标准</summary>${bandTable(q.bands)}</details>`:''}
    ${g.runs.map((_,i)=>`<h3>第 ${i+1} 轮</h3><div class="${g.arm?'grid':''}">${sides.map((side,j)=>{
     const r=rows[j*x.rounds+i]
     return `<section class="panel"><b>${esc(side.label)}</b>　${badge(num(r.score)+' 分'+(r.pending?' · 待复核':''),r.pending?'orange':r.score<80?'red':'')}
      ${info('原始回答',r.answer||'（空回答）')}${info('自动分 '+num(r.auto_score)+' · '+r.elapsed+' ms',r.reason)}
      ${r.review_flags?info('触发复核',r.review_flags):''}${r.checks.map(v=>info('人工复核 · '+esc(v.actor)+' · '+v.score+' 分',v.note)).join('')}
      <button class="link" onclick="Lab.show('report',${r.run_id},{inspectSeq:${seq}})">任务 #${r.run_id} 本题 ›</button></section>`
    }).join('')}</div>`).join('')}</div>`)
  }catch(e){toast(e.message)}
 }
 function download(id){
  save('实验-'+id,{study:id,tasks:tasks(id),...getState().analysis,
   note:'分差为当前组减同模型基准组。待复核不参与分数统计。回答变化按原文计算。离线演示仅用于流程验证。'})
 }
 return {form,init,report,list,link,findings,scan,resume,select,filter,inspect,download}
}
