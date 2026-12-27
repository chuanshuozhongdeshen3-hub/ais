"""从规划源文件生成离线手册和配套演练包。构建依赖 markdown-it-py 4.0.0。"""
from pathlib import Path
from markdown_it import MarkdownIt
from html import escape,unescape
from urllib.parse import unquote
import re,zipfile,base64
root=Path(__file__).resolve().parents[1]
src=root/'docs/项目规划'
out=root/'交付/项目规划'
out.mkdir(exist_ok=True,parents=True)
proto=(src/'评审原型.html').read_text(encoding='utf-8')
md=MarkdownIt().enable('table')
pilot=root/'docs/实用性评估/V4.2/两轮业务试点记录表.md'
sheets=[src/'README.md',*sorted(src.glob('0*.md')),src/'演练/README.md',pilot]
titles=['项目总设计','产品流程与页面','业务规则与状态','技术与数据设计','交付计划与验收','试点与运营','演练与核验记录','两轮试点记录表']
assert len(sheets)==8
paths={p.resolve():'#ch'+str(i) for i,p in enumerate(sheets)}
refs={}
def rel(p):return p.relative_to(root).as_posix()
def b64(b):return base64.b64encode(b).decode()
def dl(p,title):
    return f'<a download="{p.name}" href="data:application/octet-stream;base64,{b64(p.read_bytes())}">{title}</a>'
def convert(m):
    target=(path.parent/unquote(m[1])).resolve()
    assert target.is_file(), target
    text=m[2]
    if target in paths:return f'<a href="{paths[target]}">{text}</a>'
    if target.name=='评审原型.html':return f'<a href="#demo" data-demo>{text}</a>'
    if target.suffix=='.json':return dl(target,text)
    refs.setdefault(target,len(refs)+1)
    return f'<a href="#ref{refs[target]}">{text}<sup> {refs[target]}</sup></a>'
def flow(m):
    g=unescape(m[1])
    if 'erDiagram' in g:
        rows=[('版本','应用主档 → 业务版本 → 候选构建 → 冻结计划 → 计划项 ← 案例修订'),('执行','候选构建 → 任务 → 任务项 → 观察与回执'),('修复','问题 → 修复轮次 → 复测关联 ← 任务项'),('归档','业务版本 → 正式评估 → 证据引用 ← 任务项'),('办理','业务版本 → 决定历史')]
    elif 'flowchart TB' in g:
        rows=[('操作','工作台 / 版本 / 复核 / 评审 → 本机会话校验 → 业务处理'),('执行','任务调度 → 普通题、Agent 或实验 → 授权服务或本地推理'),('证据','观察结果和回执索引 → 诊断与问题轮次 → SQLite'),('决定','版本办理与详情查询 → 统一评审判定 → 页面、打印和导出')]
    else:
        rows=[('正常路径','发现异常 → 待整改 → 提交修复 → 待复测 → 核对证据 → 待验收 → 已关闭'),('证据不足','核对证据 → 待复核 → 补证或新测 → 重新核对'),('仍未通过','未通过、验收退回或复发 → 待整改'),('原判错误','待整改 → 确认误报并留证 → 已排除')]
    return '<div class="lanes">'+''.join(f'<div><b>{a}</b><span>{b}</span></div>' for a,b in rows)+'</div>'
nav=''
content=''
tools="""<div class="checktools" id="checktools">
<h3>本次验收记录</h3><p>逐项选择结果，填写脱敏证据编号。记录只存于本页，关闭前请导出进度。可重新载入同一格式的文件。</p>
<label>测试构建 <input id="build" placeholder="填写构建标识" maxlength="60"></label>
<button id="save">导出进度</button> <button id="open">载入进度</button>
<input id="file" type="file" accept=".json" hidden>
<p id="totals" role="status"></p><p id="notice" role="status"></p></div>"""
def row(m):
    code=m[1]
    options=''.join(f'<option>{v}</option>' for v in ['未测','符合','不符','受阻'])
    return f'<td><b>{code}</b><div class="entry" data-id="{code}"><select aria-label="{code} 验收结果">{options}</select><input aria-label="{code} 证据编号" placeholder="证据编号" maxlength="64"></div></td>'
for i,path in enumerate(sheets):
    txt=path.read_text(encoding='utf-8')
    txt=re.sub(r'^\[总设计\].*?$','',txt,flags=re.M)
    html=md.render(txt)
    html=re.sub(r'<a href="([^"]+)">(.*?)</a>',convert,html)
    html=re.sub(r'<pre><code class="language-mermaid">(.*?)</code></pre>',flow,html,flags=re.S)
    html=html.replace('<table>','<div class="scroll"><table>').replace('</table>','</table></div>')
    if i==4:
        html=re.sub(r'<td>([AB]\d\d)</td>',row,html)
        html=html.replace('<h2>2　A01',tools+'<h2>2　A01')
        assert html.count('class="entry"')==35
    if i==7:html=html.replace('</h1>','</h1><p>'+dl(pilot,'保存空白记录表 Markdown')+'</p>',1)
    if i==6:
        html=html.replace('</h1>','</h1><p>配套文件　'+'　·　'.join(dl(path.parent/p,p) for p in ['rehearse.py','check_release.py','test_prototype.cjs'])+'</p>',1)
    nav+=f'<a href="#ch{i}"><em>{i:02d}</em>{titles[i]}</a>'
    content+=f'<article id="ch{i}"><div class="label">知衡　 /　项目规划　 /　{i:02d}</div>{html}</article>'
content+='<article id="refs"><h1>仓库参考资料</h1><p>以下路径相对于 ais 仓库根目录。源码或在研说明可能随版本变化，核验结果以演练章节列明的副本为准。</p>'+''.join(f'<p id="ref{n}"><b>{n:02d}</b>　<code>{rel(p)}</code></p>' for p,n in refs.items())+'</article>'
nav+='<a href="#refs"><em>↗</em>仓库参考资料</a>'
css="""
*{box-sizing:border-box}
:root{--ink:#112f3a;--tone:#087464;--line:#dce5e6;--mid:#516874}
body{margin:0;background:#f4f7f7;color:#253f48;font:15px/1.85 'Microsoft YaHei UI','PingFang SC',system-ui,sans-serif}
a{color:var(--tone);text-underline-offset:4px;text-decoration-thickness:1px}
a:hover{color:#0b4d45}
button,select,input{font:inherit;line-height:1.55;background:#fff;color:var(--ink);border:1px solid #c4d4d7;border-radius:6px;padding:6px 11px}
button,select{cursor:pointer}
button:hover{background:#e7f2f1}
button.main{background:#096858;color:white;border-color:#096858}
:focus-visible{outline:3px solid #edb15d}
.frame{max-width:1330px;margin:0 auto;display:grid;grid-template-columns:225px minmax(0,1fr);gap:32px;padding:28px 4%}
aside{position:sticky;top:20px;align-self:start;max-height:calc(100vh - 32px);overflow:auto}
.brand{display:flex;align-items:center;gap:12px;color:var(--ink);font-size:22px;font-weight:700}
.brand svg{width:33px}
aside p,.label{font-size:13px;color:var(--mid);margin:6px 0 22px}
aside a{display:flex;align-items:center;gap:12px;padding:9px 10px;margin:2px 0;color:#38525f;text-decoration:none;border-radius:6px;font-size:14px}
aside a.now{color:#08594e;background:#dcefeb;font-weight:700}
nav{border-block:1px solid #d4dfe0;padding:12px 0;margin-bottom:18px}
em{font:500 12px/1.4 ui-monospace,monospace;opacity:.8}
aside button{margin:6px 0;width:100%;padding:9px}
article{background:white;padding:36px clamp(18px,4vw,54px);border:1px solid var(--line);border-radius:11px;margin-bottom:20px;scroll-margin-top:20px;overflow-wrap:anywhere}
h1,h2,h3,strong,b{color:var(--ink)}
h1,h2,h3{line-height:1.45}
.label{margin:0 0 12px;color:#087464;font-weight:600}
h1{font-size:clamp(24px,2.4vw,32px);margin:0 0 23px}
h2{font-size:21px;margin:36px 0 14px;border-top:1px solid var(--line);padding-top:24px}
h3{font-size:17px;margin:23px 0 8px}
p{margin:13px 0}
li{margin:6px 0}
ol,ul{padding-left:24px}
li::marker{color:var(--tone);font-weight:600}
blockquote,.checktools,.lanes{margin:22px 0;border-left:4px solid var(--tone);padding:10px 18px;background:#eef7f5}
blockquote p{margin:6px 0}
.scroll{overflow-x:auto;margin:17px 0}
table{width:100%;border-collapse:collapse;font-size:14px;line-height:1.7}
td,th{text-align:left;padding:11px 12px;vertical-align:top;border-bottom:1px solid var(--line);min-width:76px}
td:first-child{font-weight:600;min-width:105px}
th{color:#24474c;background:#eaf2f3;white-space:nowrap}
tr:nth-child(even){background:#fafcfc}
tbody tr:hover{background:#f0f7f7}
sup{font-size:10px}
code{font:13px/1.65 Consolas,monospace;background:#f2f5f5;color:#14554e;padding:2px 4px}
pre{white-space:pre-wrap;padding:13px;background:#f4f7f7;border-radius:7px}
pre code{padding:0;background:none;white-space:pre-wrap}
.lanes>div{display:grid;grid-template-columns:80px 1fr;gap:12px;padding:8px 0}
.lanes>div+div{border-top:1px solid #cee4df}
.lanes b{color:var(--tone)}
.checktools{scroll-margin-top:18px}.checktools h3{margin-top:6px}
.checktools label{margin-right:10px;display:inline-block}
.checktools button,.checktools input{margin:4px 0;max-width:100%}
#totals{font-weight:600;color:#086356}#notice{color:#983b13}
.entry select,.entry input{display:block;font-size:12px;width:88px;margin-top:4px;padding:4px 5px}
.entry select[data-state="不符"]{background:#fce9e4;color:#952813}
.entry select[data-state="符合"]{background:#e3f4e8;color:#145a32}
.entry select[data-state="受阻"]{background:#fff1d4;color:#865512}
dialog{width:99vw;max-width:1500px;height:96vh;max-height:96vh;padding:0;border:none;border-radius:10px}
dialog::backdrop{background:#08242fbb}
dialog header{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:8px 14px;color:var(--ink);font-size:14px}
iframe{display:block;width:100%;height:calc(100% - 55px);border:none}
@media(max-width:900px){
.frame{display:block;padding:12px}aside{position:static;max-height:none;padding:5px 5px 12px}aside p{margin-bottom:8px}
nav{display:flex;flex-wrap:wrap;margin-bottom:5px;padding:6px 0}aside a{font-size:13px;padding:4px 7px;gap:5px}aside button{width:auto;margin-right:9px}
article{padding:22px 16px}td,th{padding:8px}.scroll table{min-width:570px}body{font-size:14px}
}
@media print{
body{background:white;font-size:10pt}.frame{display:block;padding:0}aside,dialog,.checktools button{display:none}
article{margin:0;border:none;padding:0;break-after:page}article:last-child{break-after:auto}
h2,h3{break-after:avoid}tr,blockquote,.lanes,pre{break-inside:avoid}h1{font-size:19pt}h2{font-size:14pt}
.scroll{overflow:visible}.scroll table{min-width:0;font-size:9pt}th,td,td:first-child{min-width:0;padding:5px}
th{white-space:normal}code{font-size:8pt}a{color:var(--ink);text-decoration:none}
.entry select,.entry input{display:none}.entry:after{content:attr(data-summary);font-size:8pt;display:block}
}
"""
js=r"""
const get=id=>document.getElementById(id)
const articles=Array.from(document.querySelectorAll("article"))
const links=document.querySelectorAll('nav a')
function mark(){
 let i=0
 articles.forEach((a,j)=>{if(a.getBoundingClientRect().top<150)i=j})
 if(scrollY+innerHeight>=document.documentElement.scrollHeight-2)i=articles.length-1
 links.forEach((a,j)=>a.classList.toggle('now',i===j))
}
mark();addEventListener("scroll",mark,{passive:true})
const entries=Array.from(document.querySelectorAll('.entry'))
const values=['未测','符合','不符','受阻']
function collect(){
 return entries.map(el=>({id:el.dataset.id,state:el.querySelector('select').value,ref:el.querySelector('input').value.trim()}))
}
function update(){
 const rows=collect()
 entries.forEach((e,i)=>{
  e.querySelector('select').dataset.state=rows[i].state
  e.dataset.summary=rows[i].state+' '+rows[i].ref
 })
 get('totals').textContent=values.map(s=>s+' '+rows.filter(r=>r.state===s).length).join('　 ·　 ')+'　｜　已标结果但缺证据编号 '+rows.filter(r=>r.state!=='未测'&&!r.ref).length
}
document.addEventListener('input',e=>{if(e.target!==get('file')){update();get('notice').textContent='进度尚未导出'}})
update()
get('save').onclick=()=>{
 const data={schema:'ZH-plan-1',build:get('build').value.trim(),exported:new Date().toISOString(),rows:collect()}
 const el=document.createElement('a')
 el.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}))
 el.download='ZhiHeng-review-'+Date.now()+'.json'
 el.click();setTimeout(()=>URL.revokeObjectURL(el.href),3000)
 get('notice').textContent=data.build?'已请求导出，请保留下载的 JSON 文件。':'已导出草稿。尚未填写测试构建。'
}
get('open').onclick=()=>get('file').click()
get('file').onchange=async e=>{
 const file=e.target.files[0]
 if(!file)return
 try{
  if(file.size>65536)throw Error()
  const data=JSON.parse(await file.text())
  if(data.schema!=='ZH-plan-1'||typeof data.build!=='string'||data.build.length>60||
    !Array.isArray(data.rows)||data.rows.length!==entries.length||
    !data.rows.every((r,i)=>r.id===entries[i].dataset.id&&values.includes(r.state)&&typeof r.ref==='string'&&r.ref.length<=64))throw Error()
  if((get('build').value||collect().some(r=>r.ref||r.state!=='未测'))&&!confirm('载入会替换本页的验收进度。确定继续吗？'))return
  get('build').value=data.build
  entries.forEach((el,i)=>{el.querySelector('input').value=data.rows[i].ref;el.querySelector('select').value=data.rows[i].state})
  update()
  get('notice').textContent='已载入 35 条验收记录。'
 }catch{get('notice').textContent='文件与本表格式不一致，原进度已保留。'}
 finally{e.target.value=''}
}
document.querySelectorAll('[data-demo]').forEach(el=>el.onclick=e=>{e.preventDefault();get('demo').showModal()})
get('close').onclick=()=>get('demo').close()
get('print').onclick=()=>print()
"""
page=f"""<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>知衡 · 项目总设计与验收手册</title><style>{css}</style></head>
<body><div class="frame"><aside><div class="brand"><svg viewBox="0 0 36 40" aria-hidden="true"><path d="M18 2 34 8V19Q34 30 18 38Q2 30 2 19V8Z" fill="#086658"/><path d="m10 19 5 5 11-12" fill="none" stroke="#d8fbec" stroke-width="4"/></svg>知衡</div>
<p>项目设计与验收手册<br>2026.12.27　·　离线阅读版</p>
<nav>{nav}</nav>
<button class="main" data-demo>操作评审原型</button>
<button id="goto" onclick="location.hash='checktools'">填写 35 项验收记录</button>
<button id="print">打印手册</button>
</aside><main>{content}</main></div>
<dialog id="demo" aria-label="合成场景演练"><header>合成演练 · 不影响验收表<button id="close">返回手册</button></header>
<iframe title="评审原型" srcdoc="{escape(proto,quote=True)}"></iframe></dialog>
<script>{js}</script></body></html>"""
fn=out/'知衡项目总设计.html'
fn.write_text(page,encoding='utf-8')
print(fn,fn.stat().st_size)
with zipfile.ZipFile(out/'知衡规划与演练.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
    z.write(fn,fn.name)
    z.writestr('使用说明.txt','打开“知衡项目总设计.html”即可离线阅读和操作原型，验收记录请在关闭前单独导出。\\r\\n文件夹下的 Markdown、JSON 与脚本保持 ais 仓库的相对路径。需要运行评分和评估脚本时请在对应项目源码目录使用，详见手册“演练与核验记录”。\\r\\n本包不包含应用程序、业务数据库、外部依赖或历史交付包。引用的历史评估报告和源码说明可在对应仓库查看。'.replace('\\r\\n','\r\n'))
    for p in sheets + [src/'评审原型.html', *[src/'演练'/name for name in (
            '借阅助手8场景.json','合成演练记录.json','check_release.py',
            'rehearse.py','test_prototype.cjs')]]:
        z.write(p,rel(p))
