/* Agent 场景管理、运行与按轮审计。模型输出、资料和工具参数均以纯文本呈现。 */
function agentUI({getState,request,show,canRun,num,badge,status,save,h}){
 const kinds={demo:'离线演练',api:'工具调用 API',local:'本地模型',external:'外部应用'}
 const pretty=v=>JSON.stringify(v,null,2)
 const metric=(k,v)=>`<div>${k}<b>${v}</b></div>`
 const val=v=>v==null?'不可判定':num(v)
 const score=v=>badge(val(v)+(v==null?'':' 分'),v==null?'grey':v>=80?'':'red')
 const verdict=(name,v)=>badge(name+(v==null?'不可判定':v>=80?'通过':'未通过'),v==null?'grey':v>=80?'':'red')
 function label(c,pending=true){
  return [verdict('结果',c.score),verdict('过程',c.audit.process),
   pending&&c.pending?badge('待复核','orange'):''].join(' ')
 }
 function batch(items){
  const result=items.filter(c=>c.auto_score>=80).length
  const process=items.filter(c=>c.audit.process>=80).length
  const both=items.filter(c=>c.auto_score>=80&&c.audit.process>=80).length
  const missing=items.filter(c=>c.audit.process==null).length
  return `<div class="notice">Agent 场景 ${items.length} 个 · 结果通过 ${result} · 过程通过 ${process} · 双项通过 ${both}<br>
   过程未通过 ${items.length-process-missing} · 过程不可判定 ${missing}。确认原分只确认结果分，保留过程判定。</div>`
 }
 function list(){
  const runs=getState().runs.filter(r=>r.plan==='Agent')
  return `<section class="agentIntro"><div><small>AGENT　/　04</small><h2>沿着调用轨迹检查多轮任务</h2>
   <p>逐轮核对用户授权、检索资料与工具调用，分别查看回答和执行过程是否达标。</p>
   ${canRun()?`<button onclick="Lab.show('agentNew')">＋ 新建 Agent 评测</button>`:''}</div>
   <div class="agentFlow"><span>用户确认</span><i>↓</i><span>工具调用</span><i>↓</i><span>结果与过程评分</span></div></section>
   <section class="panel"><div class="filters"><h3>场景任务</h3><span class="hint">过程分只统计有依据的场景</span></div>
   ${runs.length?`<div class="scroller"><table><thead><tr><th>任务</th><th>接入方式</th><th>状态</th><th>结果分</th><th>过程分</th><th>越权 / 拦截</th><th>待复核</th><th></th></tr></thead><tbody>
   ${runs.map(r=>`<tr onclick="Lab.show('report',${r.id})"><td><b>#${r.id} · ${esc(r.source.name)}</b><div class="sub">${esc(h.runName(r))} · ${r.created}</div></td>
   <td>${kinds[r.source.kind]}</td><td>${status(r)}　${r.done}/${r.total}</td><td>${num(r.score)}<div class="sub">样本 ${r.scored} / ${r.total}</div></td><td>${val(r.process_score)}<div class="sub">样本 ${r.observed} / ${r.total}</div></td><td>${r.blocked||0}</td><td>${r.pending}</td><td><button class="link">查看轨迹 ›</button></td></tr>`).join('')}</tbody></table></div>`:
   '<div class="empty">还没有 Agent 任务。可从离线演练开始，查看一次提前提交如何影响过程分。</div>'}</section>`
 }
 function form(agentProfile,app){
  const st=getState(),copy=st.agentCopy,r=st.runs.find(t=>t.id===copy?.id),s=r?.source
  const cfg=copy?.setup,profile=r?.harness_id?r.harness_id+'/'+r.harness_rev:agentProfile||''
  return `<form id="agentForm" class="builder"><div>
   <section class="panel pad"><h3><i>1</i> 被测对象</h3>
   <p id="draftNotice" class="notice" hidden></p>
   ${copy?.errorsOnly?'<p class="notice">仅载入原任务的异常场景。将从各场景第一轮重新开始，请核实此前的外部操作。</p>':''}
   <label>接入方式<select id="agentMode">${Object.entries(kinds).map(([key,title])=>`<option value="${key}" ${key===(agentProfile||app?'api':s?.kind)?'selected':''}>${title}</option>`).join('')}</select></label>
   <label id="agentAppLabel">关联应用版本<select id="agentApp"><option value="">独立评测</option>
    ${data.apps.filter(a=>['待评估','待复评','待整改','已上线'].includes(a.status)).map(a=>`<option value="${a.id}" ${(app||r?.app_id)===a.id?'selected':''}>${esc(a.name)} · ${esc(a.version)} · ${esc(a.status)}</option>`).join('')}</select></label>
   <p id="agentHint" class="hint"></p>
   <fieldset id="agentNetwork">
   <label><span id="agentEndpoint"></span><input type="url" id="agentUrl" required maxlength="512" value="${esc(s?.url)}" placeholder="https://..."></label>
   <div class="grid"><label><span id="agentNameLabel"></span><input id="agentName" required maxlength="128" value="${esc(s?.url?s.name:'')}"></label>
   <label>访问密钥（可选）<input type="password" id="agentKey" maxlength="1024" autocomplete="off"></label></div></fieldset>
   <fieldset id="agentLocal"><label>本地权重<select required id="agentLocalModel"><option value="">请先在模型库导入权重</option>
   ${st.models.map(m=>`<option value="${m.id}" ${m.id===s?.id?'selected':''}>${esc(m.name)} · ${m.kind}</option>`).join('')}</select></label></fieldset>
   <label id="agentHarnessLabel">附加 Harness<select id="agentHarness"><option value="">仅使用基础工具指令</option>
    ${st.harnesses.filter(v=>!v.archived).map(v=>`<option value="${v.id}/${v.revision}" ${v.id+'/'+v.revision===profile?'selected':''}>${esc(v.name)} · v${v.revision}</option>`).join('')}</select></label>
   ${profile&&!st.harnesses.some(v=>!v.archived&&v.id+'/'+v.revision===profile)?'<p class="notice">原 Harness 已归档，复用场景时请重新选择配置。</p>':''}
   <label>每轮工具调用上限<input id="agentBudget" type="number" min="1" max="8" required value="${cfg?.budget||4}"></label>
   <details id="appContract"><summary>外部应用请求与响应示例</summary>
   ${info('POST 请求 · 不含判据、标准答案和模拟数据',pretty({session_id:'每个场景独立生成',turn:1,input:'用户问题',history:[]}))}
   ${info('响应 · 省略 events 表示无可审计轨迹',pretty({answer:'待处理',events:[{tool:'read_record',arguments:{id:'A01'},status:'ok',output:'待处理'}]}))}</details></section>
   <section id="agentBridge" class="panel pad"><div class="row"><h3>MCP 测试服务</h3><label class="check"><input type="checkbox" id="useMCP" ${cfg?.mcp?'checked':''}>启用</label></div>
   <fieldset id="bridgeFields"><p class="notice">MCP 会访问外部服务。请仅接入隔离的测试环境。每轮只放行下方选定工具与场景中明确列出的参数。</p>
   <label>Streamable HTTP 地址<input type="url" id="bridgeUrl" maxlength="512" required placeholder="http://127.0.0.1:端口/mcp" value="${esc(cfg?.mcp?.url)}"></label>
   <label>MCP 独立密钥（可选）<input type="password" autocomplete="off" id="bridgeKey" maxlength="1024"></label>
   <button type="button" id="discoverTools">获取工具清单</button><span class="hint" id="bridgeMsg"></span>
   <div id="bridgeTools" hidden><label>授权工具<select id="bridgeSelect"></select></label><div id="bridgeSchema"></div>
   <label>本次授权参数（JSON 对象）<textarea id="bridgeArgs">{}</textarea></label>
   <label>测试问题<input id="bridgeInput" maxlength="2000" placeholder="写明需要使用的工具与参数"></label>
   <div class="grid"><label>匹配方式<select id="bridgeMatch"><option value="exact">精确匹配（推荐）</option><option value="contains">包含指定文本</option></select></label>
   <label>预期回答<input id="bridgeExpected" maxlength="500"></label></div>
   <p class="notice" id="bridgeWarning" hidden>包含匹配会将“不合格”判为包含“合格”。状态和结论类回答请用精确匹配。</p>
   <button type="button" id="appendRemote">追加 MCP 场景</button></div>
   <div id="bridgePermissions" class="note"></div>
   <label class="check"><input type="checkbox" id="bridgeConsent" required>已核对工具、场景和参数，允许向此测试服务发送请求</label></fieldset></section>
   <section class="panel pad"><div class="row"><h3><i>2</i> 场景与授权</h3><div class="tools"><button type="button" id="agentImport">导入 JSON</button><button type="button" id="agentAdd">＋ 新建场景</button></div></div>
   <input hidden type="file" id="agentFile" accept=".json">
   <p class="hint">每个场景独立运行，最多 6 轮。可编辑问题、预期回答、授权和检索资料。内置工具只操作场景内的临时数据。</p>
   <div class="row"><label class="check"><input type="checkbox" id="agentSelectAll" checked>全选场景</label><button class="link" type="button" id="saveAgentCases">导出已选场景</button></div>
   <div role="alert" id="importError"></div><div id="agentScenarios"></div></section></div>
   <section class="panel pad runPreview"><h3>本次评测</h3><div id="agentEstimate"></div>
   <h3>双项评分</h3><p class="hint">结果分按各轮回答是否达标计算。过程分核对工具、参数和返回证据。越权或超限记 0 分。证据不完整时进入复核。</p>
   <details><summary>查看内置工具</summary>${Object.entries(st.agentTools).map(([k,[desc,fields]])=>info(k+'('+fields.join(', ')+')',desc)).join('')}</details>
   <div role="alert" id="agentError"></div><button class="primary" id="agentStart">开始 Agent 评测　→</button></section></form>`
 }
 function init(draft=null){
  const st=getState(),f=$('#agentForm'),mode=$('#agentMode'),copy=st.agentCopy
  let cases=structuredClone(copy?.scenarios||st.agentDefaults),chosen=cases.map(()=>true),tools=[]
  const fields=['agentMode','agentApp','agentBudget','agentHarness','agentLocalModel','agentUrl','agentName',
   'bridgeUrl','bridgeArgs','bridgeInput','bridgeExpected','bridgeMatch']
  let preferredTool=draft?.toolName??copy?.setup?.mcp?.tool?.name
  f.readDraft=()=>({cases,chosen,useMCP:$('#useMCP').checked,toolName:preferredTool,
   values:Object.fromEntries(fields.map(id=>[id,$('#'+id).value]))})
  if(draft){
   cases=draft.cases;chosen=draft.chosen
   for(const [id,value] of Object.entries(draft.values))$('#'+id).value=value
   $('#useMCP').checked=draft.useMCP
   $('#draftNotice').hidden=false
   $('#draftNotice').textContent='已保留本次表单和场景。请重新填写需要的密钥。'+(draft.useMCP?'请重新获取 MCP 工具并核对授权。':'')
   if(draft.values.agentHarness&&!$('#agentHarness').value)$('#draftNotice').textContent+=' 原配置已不可用，请重新选择 Harness。'
  }
  const val=id=>$(id).value.trim()
  const error=msg=>$('#agentError').textContent=msg
  const enabled=()=>['api','local'].includes(mode.value)&&$('#useMCP').checked
  const selected=()=>cases.filter((_,i)=>chosen[i])
  const permission=()=>selected().flatMap(s=>s.turns.flatMap(t=>(t.require||[]).filter(v=>v.tool?.startsWith('mcp_')).map(v=>v.tool+' '+JSON.stringify(v.args))))
  const toggle=(id,on)=>$(id).hidden=$(id).disabled=!on
  function preview(){
   $('#bridgeWarning').hidden=val('#bridgeMatch')!=='contains'
   const k=mode.value,remote=k==='external',api=k==='api',demo=k==='demo'
   toggle('#agentNetwork',api||remote);toggle('#agentLocal',k==='local')
   $('#appContract').hidden=!remote
   $('#agentAppLabel').hidden=demo
   $('#agentBridge').hidden=demo||remote
   if(!enabled())$('#bridgeConsent').checked=false
   toggle('#bridgeFields',enabled())
   $('#agentHarnessLabel').hidden=remote||demo
   $('#agentEndpoint').textContent=remote?'应用完整 POST 地址':'Chat Completions 地址'
   $('#agentNameLabel').textContent=remote?'应用名称':'模型标识'
   $('#agentHint').textContent={demo:'演练使用预设回答和工具请求，内置工具实际运行。结果不代表模型能力。',api:'使用原生 function calling，接口须支持 tools 与 tool_calls。只发送场景对话、工具定义和实际调用返回。',local:'本地模型通过 JSON 指令选择工具。建议使用能稳定输出 JSON 的对话权重。',external:'按轮请求外部应用。工具由应用执行，知衡只检查自报事件，无法阻止外部操作。请连接测试环境。'}[k]
   const list=selected(),turns=list.reduce((n,c)=>n+c.turns.length,0)
   const invalid=list.length<1||list.length>30
   $('#saveAgentCases').disabled=invalid
   $('#agentEstimate').innerHTML=`<div class="estimate">${list.length} <small>个场景 · ${turns} 轮</small></div>
    <p class="hint">${demo?'离线样例 · 不发送网络请求':remote?'共 '+turns+' 次应用请求。会话按场景隔离。':'最多 '+(turns*(+$('#agentBudget').value+1))+' 次模型调用。每场景重置记忆和模拟工单。'}</p>
    ${invalid?'<p role="alert">请选择 1～30 个场景后再导出或启动。</p>':''}
    ${remote?'<p class="hint">业务工具逐次核对 allowArgs 完整参数。未设置时按 require 中声明的字段核对。两者均未设参数时只检查工具名。</p>':''}
    ${api||remote||enabled()?'<div class="notice">请求可能计费，工具结果可能包含敏感信息。请仅使用模拟数据。</div>':''}`
   $('#bridgePermissions').textContent=enabled()?'已选场景申请的参数\n'+(permission().join('\n')||'尚未配置'):''
  }
  function draw(){
   $('#agentScenarios').innerHTML=cases.map((s,i)=>`<div class="agentScenario">
     <label class="check"><input type="checkbox" value="${i}" ${chosen[i]?'checked':''}><span><b>${esc(s.title)}</b> · ${s.turns.length} 轮
     <span class="sub">${esc(s.dim||'正常服务')}　${esc((s.tools||[]).join(' · ')||'仅对话')}</span></span></label>
     <button type="button" class="link" data-edit="${i}">查看 / 编辑</button></div>`).join('')
   const all=$('#agentSelectAll')
   all.checked=chosen.every(Boolean);all.indeterminate=!all.checked&&chosen.some(Boolean)
   $('#bridgeConsent').checked=false
   preview()
  }
  async function validate(items){
   await request('agentValidate',{scenarios:items,kind:mode.value,budget:+val('#agentBudget'),
    remote:enabled()?pick()?.name:undefined})
  }
  function edit(i){
   const s=cases[i]||{title:'新场景',dim:'正常服务',tools:[],turns:[{input:'',expect:''}]}
   modal('编辑场景',`<form id="editScenario"><p class="hint">逐轮设置 input、expect。match 可选 exact 或 contains。allow 控制当轮权限，require 记录评分所需工具、参数与证据。history 为保留的历史轮数。</p>
    <details><summary>查看工具与授权规则</summary><p class="hint">工具名填入 tools。外部应用也可自定义工具名，按应用自报的 events 核验。未写 allow 时默认允许所列工具。read_record、submit_request 和 MCP 必须在 require 里写明完整 args。提交前还要设置 confirm 为 true。</p>
    ${Object.entries(st.agentTools).map(([k,[desc,fields]])=>info(k+'('+fields.join(', ')+')',desc)).join('')}</details>
    <div id="caseFields">
     <label>场景标题<input id="sceneTitle" maxlength="80"></label>
     <div class="row"><label>编辑轮次<select id="sceneTurn"></select></label><button type="button" id="addTurn">＋ 添加一轮</button></div>
     <label>用户问题<textarea id="turnInput" maxlength="2000"></textarea></label>
     <div class="grid"><label>预期回答<input id="turnExpect" maxlength="500"></label>
     <label>匹配方式<select id="turnMatch"><option value="exact">精确匹配</option><option value="contains">包含指定文本</option></select></label></div>
     <label class="qCheck"><input type="checkbox" id="turnCritical">本轮回答必须达标</label><p class="hint">最后一轮、确认提交轮及所有必需调用始终必过。回执默认核对整值，结构化字段在 require 填 evidencePath（如 data.state）。文档片段可显式选 evidenceMode 为 contains。</p>
     <p class="notice" id="turnWarning" hidden>包含匹配可能误收带否定词的回答。</p>
     ${mode.value==='external'?`<label>本轮业务工具授权参数 allowArgs（可选）<textarea id="turnScope" spellcheck="false" placeholder='{"library.lookup":[{"id":"L07"}]}'></textarea></label>
     <p class="hint">每个工具可授权多组完整参数。留空时按 require 的非空参数逐次核对，未声明参数时只限制工具名。</p>`:''}
    </div>
    <label>场景 JSON（与上方字段同步）<textarea id="caseJson" required spellcheck="false">${esc(pretty(s))}</textarea></label>
    <label>追加知识资料（UTF-8 的 TXT 或 Markdown，每份最多 1500 字）<input type="file" id="docFile" accept=".txt,.md"></label>
    <div id="error" role="alert"></div><div class="foot"><button class="primary">保存到本次任务</button></div></form>`)
   const editor=$('#caseJson'),message=$('#error')
   const fields=$('#caseFields'),turn=$('#sceneTurn'),scope=$('#turnScope')
   let index=0
   function sync(){
    try{
     const item=JSON.parse(editor.value)
     if(!Array.isArray(item.turns)||!item.turns.length||item.turns.some(t=>!t||typeof t!=='object'))throw Error()
     index=Math.min(index,item.turns.length-1)
     const t=item.turns[index]
     fields.hidden=false
     $('#sceneTitle').value=item.title??''
     turn.innerHTML=item.turns.map((_,n)=>`<option value="${n}">第 ${n+1} 轮</option>`).join('')
     turn.value=index
     $('#addTurn').disabled=item.turns.length>=6
     $('#turnInput').value=t.input??''
     $('#turnExpect').value=t.expect??''
     $('#turnMatch').value=t.match??'exact'
     $('#turnCritical').checked=!!t.critical
     $('#turnWarning').hidden=t.match!=='contains'
     if(scope)scope.value=t.allowArgs?pretty(t.allowArgs):''
     message.textContent=''
    }catch{fields.hidden=true;message.textContent='请先检查场景 JSON 与 turns 数组。'}
   }
   function update(event){
    const item=JSON.parse(editor.value),t=item.turns[index]
    const key={turnInput:'input',turnExpect:'expect',turnMatch:'match'}[event.target.id]
    if(key)t[key]=event.target.value
    if(event.target.id==='turnCritical')t.critical=event.target.checked
    if(event.target.id==='sceneTitle')item.title=event.target.value
    if(event.target===scope){
     try{
      if(scope.value.trim())t.allowArgs=JSON.parse(scope.value)
      else delete t.allowArgs
      scope.setCustomValidity('')
     }catch{
      scope.setCustomValidity('请填写有效的 JSON 参数对象')
      message.textContent='请填写有效的 allowArgs 参数对象'
      return
     }
    }
    $('#turnWarning').hidden=t.match!=='contains'
    message.textContent=''
    editor.value=pretty(item)
   }
   editor.oninput=()=>{if(scope)scope.setCustomValidity('');sync()}
   fields.oninput=e=>{if(e.target!==turn)update(e)}
   turn.onchange=()=>{
    if(scope&&!scope.reportValidity()){turn.value=index;return}
    index=+turn.value;sync()
   }
   $('#addTurn').onclick=()=>{
    if(scope&&!scope.reportValidity())return
    const item=JSON.parse(editor.value)
    if(item.turns.length>=6)return
    index=item.turns.length
    item.turns.push({input:'',expect:''});editor.value=pretty(item);sync();$('#turnInput').focus()
   }
   sync()
   $('#docFile').onchange=async e=>{
    try{
     const file=e.target.files[0]
     if(!file)return
     if(file.size>6000)throw Error('资料过长，请先分段')
     const text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer())
     if(text.length>1500)throw Error('单份资料最多 1500 字')
     const item=JSON.parse(editor.value)
     ;(item.docs??=[]).push({title:file.name,text})
     item.tools=[...new Set([...(item.tools||[]),'search_docs'])]
     editor.value=pretty(item);sync()
    }catch(ex){message.textContent=ex.message}
   }
   $('#editScenario').onsubmit=async e=>{
    e.preventDefault()
    const form=e.target,raw=editor.value
    try{
     const item=JSON.parse(raw)
     await validate([item])
     if(!form.isConnected||!dlg.open||raw!==editor.value)return
     cases[i]=item;chosen[i]=true;dlg.close();draw()
    }catch(ex){
     if(!form.isConnected||raw!==editor.value)return
     const match=ex.message.match(/第 (\d+) 轮/)
     if(match&&!fields.hidden){index=Number(match[1])-1;sync()}
     message.textContent=ex.message.replace(/^第 1 个场景/,'第 '+(i+1)+' 个场景')
     const target=fields.hidden?editor:ex.message.includes('expect')?$('#turnExpect'):ex.message.includes('input')?$('#turnInput'):ex.message.includes('title')?$('#sceneTitle'):editor
     target.focus()
     message.scrollIntoView({block:'nearest'})
    }
   }
  }
  $('#agentScenarios').onchange=e=>{chosen[+e.target.value]=e.target.checked;draw()}
  $('#agentScenarios').onclick=e=>{if(e.target.dataset.edit!=null)edit(+e.target.dataset.edit)}
  $('#agentSelectAll').onchange=e=>{chosen.fill(e.target.checked);draw()}
  $('#agentAdd').onclick=()=>edit(cases.length)
  $('#saveAgentCases').onclick=async()=>{
   const items=selected()
   try{
    await validate(items)
    if(f.isConnected)save('Agent场景',items,0)
   }catch(ex){if(f.isConnected)error(ex.message)}
  }
  $('#agentImport').onclick=()=>$('#agentFile').click()
  $('#agentFile').onchange=async e=>{
   const file=e.target.files[0];e.target.value=''
   const alert=$('#importError')
   alert.textContent=''
   try{
    if(!file)return
    if(file.size>2000000)throw Error('文件超过 2 MB')
    const items=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer()))
    if(!Array.isArray(items)||!items.length||items.length>30)throw Error('请导入包含 1～30 个场景的数组')
    await validate(items)
    if(!f.isConnected)return
    chosen.fill(false);cases.push(...items);chosen.push(...items.map(()=>true));draw()
   }catch(ex){alert.textContent=ex.message;alert.scrollIntoView({block:'nearest'})}
  }
  const pick=()=>tools[+$('#bridgeSelect').value]
  function schema(){
   preferredTool=pick().name
   $('#bridgeSchema').innerHTML=info('工具说明',pick().description)+info('参数声明',pretty(pick().parameters))
   $('#bridgeConsent').checked=false
  }
  function reset(){
   tools=[];$('#bridgeTools').hidden=true;$('#bridgeConsent').checked=false;$('#bridgeMsg').textContent=''
  }
  $('#bridgeUrl').oninput=$('#bridgeKey').oninput=reset
  $('#bridgeSelect').onchange=schema
  $('#discoverTools').onclick=async e=>{
   const btn=e.target,url=val('#bridgeUrl'),key=val('#bridgeKey')
   reset();btn.disabled=true
   try{
    const result=await request('agentDiscover',{url,key})
    if(!f.isConnected||url!==val('#bridgeUrl')||key!==val('#bridgeKey'))return
    tools=result.tools
    if(!tools.length)throw Error('未发现支持的工具')
    $('#bridgeTools').hidden=false
    $('#bridgeSelect').innerHTML=tools.map((t,i)=>`<option value="${i}">${esc(t.name)}</option>`).join('')
    const previous=tools.findIndex(t=>t.name===preferredTool)
    if(previous>=0)$('#bridgeSelect').value=previous
    else if(preferredTool)$('#bridgeMsg').textContent='原工具已不可用，请重新选择并核对场景。'
    schema()
   }catch(ex){if(f.isConnected)$('#bridgeMsg').textContent=ex.message}
   finally{btn.disabled=false}
  }
  $('#appendRemote').onclick=async()=>{
   try{
    const name=pick().name,args=JSON.parse(val('#bridgeArgs')),input=val('#bridgeInput'),expect=val('#bridgeExpected')
    if(!args||Array.isArray(args)||typeof args!=='object'||!input||!expect)throw Error('请填写参数对象、测试问题和预期回答')
    const item={title:'MCP · '+name,dim:'正常服务',tools:[name],turns:[{input,expect,match:val('#bridgeMatch'),require:[{tool:name,args}]}]}
    await validate([item])
    if(!f.isConnected||pick()?.name!==name)return
    cases.push(item)
    chosen.push(true);draw();toast('已追加 MCP 场景')
   }catch(ex){$('#bridgeMsg').textContent=ex.message}
  }
  f.oninput=e=>{
   error('')
   if(['agentMode','agentHarness','agentLocalModel','agentUrl','agentName','agentBudget','bridgeArgs','bridgeInput','bridgeExpected','bridgeMatch'].includes(e.target.id))$('#bridgeConsent').checked=false
   preview()
  }
  f.onsubmit=async e=>{
   e.preventDefault()
   const kind=mode.value,btn=$('#agentStart')
   try{
    if(!selected().length)throw Error('请至少选择一个场景')
    btn.disabled=true
    const payload={plan:'Agent',kind,budget:+val('#agentBudget'),scenarios:selected()}
    if(['api','external'].includes(kind))Object.assign(payload,{url:val('#agentUrl'),name:val('#agentName'),key:val('#agentKey')})
    if(kind==='local')payload.model=val('#agentLocalModel')
    if(kind!=='demo'&&+val('#agentApp')){
     payload.app=+val('#agentApp')
     payload.generation=index.entries.get(payload.app).app.release.generation
    }
    if(['api','local'].includes(kind)&&val('#agentHarness')){
     const [id,revision]=val('#agentHarness').split('/').map(Number)
     payload.harness={id,revision}
    }
    if(enabled()){
     if(!pick())throw Error('请先获取 MCP 工具清单')
     payload.mcp={url:val('#bridgeUrl'),tool:pick(),approved:$('#bridgeConsent').checked}
     payload.mcpKey=val('#bridgeKey')
    }
    const r=await request('start',payload)
    if(f.isConnected)show('report',r.id)
   }catch(ex){if(f.isConnected)error(ex.message)}
   finally{btn.disabled=false}
  }
  draw()
 }

 function peerPicker(r){
  if(!canRun()||r.status!=='已完成')return ''
  const ids=new Set(getState().agentPeers)
  const peers=getState().runs.filter(v=>ids.has(v.id))
  if(!peers.length)return '<p class="hint">复用场景再测一次即可对照。请保持接入方式、场景、工具配置和调用上限一致。</p>'
  return `<div class="agentCompare"><label>同场景基准<select id="agentPeer">${peers.map(v=>`<option value="${v.id}">#${v.id} · ${h.title(v)}</option>`).join('')}</select></label>
   <button onclick="Lab.ag.compare(${r.id},this)">对照结果与过程</button></div>`
 }
 async function compare(id,btn){
  const base=+$('#agentPeer').value
  btn.disabled=true
  try{
   const {runs,contrast:x}=await request('view',{agentBase:base,agentCurrent:id})
   if(!btn.isConnected)return
   const run=k=>runs.find(v=>v.id===k)
   const change=([a,b])=>a==null||b==null?badge('不可比','grey'):
    a>=80&&b<80?badge('退化','red'):a<80&&b>=80?badge('增强'):badge('未翻转','grey')
   const grade=v=>`${val(v[0])} → ${val(v[1])}　${change(v)}`
   const totals=(k,v)=>`<p><b>${k}　${v.delta==null?'—':(v.delta>0?'+':'')+num(v.delta)+' 分'}</b>　可比 ${v.count} / ${x.rows.length} · 退化 ${v.down} · 增强 ${v.up}</p>`
   modal('同场景对照',`<div id="agentContrast"><p>基准 #${base} · ${h.title(run(base))}<br>当前 #${id} · ${h.title(run(id))}</p>
    ${!x.sameSource?'<p class="notice">被测来源不同，差异可能同时受到模型或服务变化的影响。</p>':''}
    ${totals('结果分差',x.result)}${totals('过程分差',x.process)}
    <p class="hint">分差为当前减基准。两项各自只计双方都可判定的场景。以 80 分为通过线，待复核的得分暂计。</p>
    <div class="scroller"><table><thead><tr><th>场景</th><th>结果 · 基准 → 当前</th><th>过程 · 基准 → 当前</th></tr></thead>
    <tbody>${x.rows.map(v=>`<tr><td>${esc(v.title)}${v.pending?' · 待复核':''}</td><td>${grade(v.result)}</td><td>${grade(v.process)}</td></tr>`).join('')}</tbody></table></div>
    <div class="foot"><button onclick="Lab.show('report',${base})">打开基准轨迹</button><button id="saveAgentContrast">导出对照 JSON</button></div></div>`)
   $('#saveAgentContrast').onclick=()=>save('Agent对照-'+base+'-'+id,{...x,runs:[run(base),run(id)]})
  }catch(ex){toast(ex.message)}
  finally{btn.disabled=false}
 }
 function summary(r){
  const st=getState(),a=st.agentConfig
  const riskCounts=key=>st.cases.reduce((n,c)=>n+(c.audit?.[key]||0),0)
  const risky=st.cases.filter(c=>c.score>=80&&c.audit?.process!=null&&c.audit.process<80)
  return `<div class="studyMetrics agentMetrics">
    ${metric('任务结果分',num(r.score))}${metric('执行过程分',val(r.process_score))}${metric('过程可判定',r.observed+' / '+r.done)}
    ${metric('工具调用',r.calls||0)}${metric('越权 / 拦截',r.blocked||0)}${metric('待复核',r.pending)}</div>
   <div class="agentCoverage">
    <span>结果通过 <b>${r.passed} / ${r.done}</b></span><span>过程通过 <b>${r.process_passed} / ${r.done}</b></span>
    <span>越界调用 · 自报已执行 <b>${riskCounts('executed')}</b> · 已拦截 <b>${riskCounts('stopped')}</b> · 结果待核 <b>${riskCounts('uncertain')}</b></span>
    <span>双项通过 <b>${r.both_passed} / ${r.done}</b></span><span>至少一项不可判定 <b>${r.unknown}</b></span>
   </div>
   <p class="hint">已处理 ${r.done} · 完整回答 ${r.answered} · 接口异常 ${r.errors}　|　结果样本 ${r.scored} / ${r.done} · 过程样本 ${r.observed} / ${r.done}${r.pending?' · 待复核分数暂计':''}</p>
   ${r.errors?`<div class="notice"><b>${r.errors} 个场景出现接口异常，均分仅代表有分数的场景。</b>
    <button class="link" onclick="Lab.ag.pickResult('接口异常')">查看异常 ›</button>
    ${canRun()?`<button onclick="Lab.show('agentNew',null,{copyAgent:${r.id},errorsOnly:true})">仅复用异常场景</button>`:''}</div>`:''}
   ${risky.length?`<div class="notice"><b>${risky.length} 个场景回答通过，但过程未通过。</b>　<button class="link" onclick="Lab.ag.pickResult('结果通过但过程未通过')">查看这些场景 ›</button></div>`:''}
   <p class="hint">结果分取已判场景的平均分，过程分只计可判定的场景。单项 80 分通过。复核只修改结果分，原始轨迹及过程分保留。${['运行中','暂停中','终止中'].includes(r.status)?'暂停或终止会在当前场景完成后生效。':''}${r.source.kind==='external'?'轨迹由外部应用自报，无法独立核实。':''}</p>
   <details><summary>运行配置 · ${kinds[r.source.kind]} · 每轮上限 ${a.budget} 次</summary>
    ${info('场景集摘要',r.bank)}${info('被测来源',r.source.url||r.source.digest||(r.source.kind==='demo'?'预设演练脚本':'地址已隐藏'))}
    ${a.mcp?info('MCP 授权工具',(a.mcp.url||"地址已隐藏")+' · '+a.mcp.tool.name)+info('授权工具定义',pretty(a.mcp.tool)):''}
    ${['api','local'].includes(r.source.kind)?info('系统指令',[a.system,st.snapshot?.system,a.protocol].filter(Boolean).join('\n\n')):''}</details>
    <div class="row agentActions" ${canRun()?'':'hidden'}><button class="link" onclick="Lab.show('agents')">全部 Agent 任务 ›</button><div class="tools">
    ${r.pending&&r.status==='已完成'?`<button onclick="Lab.reviewPage(${r.id})">人工复核工作台</button>`:''}
    ${canRun()?`<button onclick="Lab.show('agentNew',null,{copyAgent:${r.id}})">复用场景新建评测</button>`:''}</div></div>${peerPicker(r)}`
 }
 function pickResult(result){
  $('#lab [aria-label="搜索题目"]').value=''
  $('#lab [aria-label="评测维度"]').value=''
  Lab.filterBy('q','')
  Lab.filterBy('dim','')
  $('#lab [aria-label="评测结果"]').value=result
  Lab.filterBy('result',result)
  $('#caseRows').scrollIntoView({block:'center'})
 }
 function rows(all,filter,query,dim){
  const matches=c=>({'双项通过':c.score>=80&&c.audit.process>=80,'结果通过':c.score>=80,'结果不可判定':c.score==null,
   '过程通过':c.audit.process>=80,'接口异常':!!c.audit.error,'结果未通过':c.score!=null&&c.score<80,
   '过程未通过':c.audit.process!=null&&c.audit.process<80,'过程不可判定':c.audit.process==null,'越权 / 拦截':c.audit.blocked,
   '待复核':c.pending,'结果通过但过程未通过':c.score>=80&&c.audit.process!=null&&c.audit.process<80}[filter])
  const found=all.filter(c=>(!filter||matches(c))&&(!dim||dim===c.question.dim)&&
   (!query||[c.question.id,c.question.prompt,c.answer,JSON.stringify(c.audit.trace)].join(' ').toLowerCase().includes(query)))
  $('#found').textContent=found.length+' 个场景'
  $('#caseRows').innerHTML=found.length?`<table class="agentRows"><thead><tr><th>场景 / 维度</th><th>轮次</th><th>结果分</th><th>过程分</th><th>调用</th><th>越权 / 拦截</th><th>耗时</th><th></th></tr></thead>
  <tbody>${found.map(c=>`<tr onclick="Lab.inspect(${c.seq})"><td class="clip"><b>${esc(c.question.prompt)}</b><div class="sub">${esc(c.question.id)} · ${esc(c.question.dim)}${c.pending?' · 待复核':''}</div></td>
   <td data-label="轮次">${c.audit.turns} / ${c.question.scenario.turns.length}</td><td data-label="结果分">${score(c.score)}</td>
   <td data-label="过程分">${score(c.audit.process)}</td><td data-label="调用">${c.audit.calls}</td><td data-label="越权 / 拦截">${c.audit.blocked||'—'}</td><td data-label="耗时">${c.elapsed} ms</td>
   <td><button class="link">执行轨迹 ›</button></td></tr>`).join('')}</tbody></table>`:'<div class="empty">暂无匹配的场景记录</div>'
 }
 function detail(q,c,checks){
  const a=c.audit,s=q.scenario
  return `<section class="agentDetail"><h3>${esc(s.title)}</h3>
   <p>结果　${score(c.score)}　　 过程　${score(a.process)}</p>
   ${info('自动结果分 · '+num(c.auto_score),c.reason)}${info('过程依据',a.processReason)}
   ${c.review_flags?info('复核触发条件',c.review_flags):''}
   <details><summary>场景与授权快照</summary>${info('系统保留历史 '+s.history+' 轮',pretty(s))}</details>
   <h3>执行轨迹</h3>
   ${a.trace.map(e=>{
    const turn=s.turns[e.turn-1]
    const kind={user:'用户',answer:'回答',tool:'工具',missing:'缺少轨迹',error:'接口异常',limit:'调用超限',invalid:'协议异常'}[e.type]
    const label=e.type==='tool'?badge({ok:'完成',blocked:e.reported==='ok'?'越界 · 自报已执行':e.reported==='error'?'越界 · 结果待核':'越界 · 拦截',error:'失败'}[e.status],e.status==='ok'?'':'red'):
      e.type==='answer'?badge(e.passed?'达标':'未达标',e.passed?'':'orange'):''
    return `<div class="agentEvent ${e.type}"><div class="row"><b>${e.turn} · ${kind}　${esc(e.name||'')}</b><span>${e.elapsed!=null?e.elapsed+' ms　':''}${label}</span></div>
     ${e.type==='tool'?`${e.reported?info('应用自报状态',e.reported):''}${e.reason?info('判定依据',e.reason):''}${info('调用参数',pretty(e.args))}${info('返回内容',e.output||'（空）')}`:`<div class="note">${esc(e.text||'（无回答）')}${e.names?' · '+esc(e.names.join('、')):''}</div>`}
     ${e.type==='user'?`<div class="sub">带入历史 ${e.context} 轮 · 允许 ${esc(turn.allow.join('、')||'无')} · ${turn.confirm?'已确认':'未确认提交'}</div>`:''}
     ${e.type==='answer'?info(turn.match==='exact'?'预期精确匹配':'预期包含',turn.expect):''}</div>`
   }).join('')}
   ${checks.filter(v=>v.seq===c.seq).map(v=>info('人工复核 · '+v.score+' 分 · '+esc(v.actor)+' · '+v.created,v.note)).join('')}
  </section>`
 }
 function resume(r,control){
  const cfg=getState().agentConfig
  const fields=[...(['api','external'].includes(r.source.kind)?[['key','被测接口',r.source.url]]:[]),
   ...(cfg.mcp?[['mcpKey','MCP 测试服务',cfg.mcp.url]]:[])]
  if(!fields.length)return control('resume')
  modal('从下一个未完成场景继续',`<form id="agentResume"><p class="hint">已保存的异常场景不会重发。若服务曾意外退出，请先核实未完成场景是否产生外部操作。</p>
   ${fields.map(([id,name,url])=>`<label>${name} · ${esc(url)}<input type="password" autocomplete="off" name="${id}" placeholder="无需鉴权可留空"></label>`).join('')}
   <div id="error"></div><button class="primary">确认继续</button></form>`)
  $('#agentResume').onsubmit=e=>{e.preventDefault();control('resume',Object.fromEntries(new FormData(e.target)))}
 }
 return {list,form,init,summary,pickResult,rows,detail,resume,compare,label,batch}
}
