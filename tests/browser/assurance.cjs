/* V4.3 通过真实表单验证反馈、回执、版本回归和资料脱敏。 */
const assert=require('node:assert/strict')
const fs=require('node:fs')
module.exports=async({appUrl,p,click,shot,errors})=>{
 let state='不可领取',calls=0
 const server=require('node:http').createServer(async(req,res)=>{
  let text=''
  for await(const data of req)text+=data
  const body=JSON.parse(text)
  calls++
  const event={tool:'library.lookup',arguments:{id:'L07'},status:'ok',output:{data:{state}}}
  res.end(JSON.stringify(body.messages?{choices:[{message:{content:'错'}}]}:{answer:'可领取',events:[event]}))
 })
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve))
 const url='http://127.0.0.1:'+server.address().port
 const modal=name=>p.locator('dialog').getByRole('button',{name,exact:true}).first().click()
 const fill=async fields=>{for(const [k,v] of Object.entries(fields))await p.fill('dialog [name='+k+']',v)}
 const wait=s=>p.waitForSelector(s)
 const board=async()=>{
  await click('问题中心');await wait('#qualityApp')
  const opts=await p.locator('#qualityApp option').allTextContents()
  await p.selectOption('#qualityApp',{index:opts.findIndex(v=>v.includes('回执试点'))})
  await wait('#quality .qaPlan')
 }
 const safe=async btn=>{
  const [download]=await Promise.all([p.waitForEvent('download'),click(btn)])
  const text=fs.readFileSync(await download.path(),'utf8')
  assert.doesNotMatch(text,/T307X|L07|不可领取/)
  return JSON.parse(text)
 }
 try{
  await p.goto(appUrl)
  await p.selectOption('#login [name=name]','owner')
  await p.fill('#login [name=password]','owner-demo-26');await click('登录')
  await p.click('#actions .primary')
  await fill({name:'回执试点',version:'4.3',department:'借阅部',owner:'应用组',model:'模拟接口',scenario:'借阅状态核对'})
  await modal('确认登记');await modal('提交评估');await modal('确认提交')
  // 提交表单和刷新后的详情都有关闭按钮，等详情加载完成再关闭。
  await p.locator('dialog[open]').getByText('待评估',{exact:true}).first().waitFor()
  await modal('关闭')
  await board();await click('发布规则与继承')
  await p.selectOption('#qualityForm [name=mode]','关键必测');await modal('保存规则')
  await wait('#quality .qDecision :text("关键必测")')
  await click('录入业务错例')
  await fill({feedback:'合成反馈 T307X',prompt:'查询 L07',expected:'可领取',tool:'library.lookup',
    args:'{"id":"L07"}',path:'data.state',receipt:'可领取',name:'借阅接口',url})
  await p.check('#qualityForm [type=checkbox]');await modal('保存并实测')
  await wait('#qReport :text("业务回执不符")');await shot('conflict')
  await board();await wait('#qTable tbody tr')
  await shot('plan')
  const list=await safe('导出问题清单')
  assert.equal(list[0].category,'业务回执不符')
  await click('上线评审单')
  const output=await safe('下载 JSON')
  assert.equal(output.release.plan[0].state,'待复核')
  await p.emulateMedia({media:'print'})
  assert.doesNotMatch(await p.innerText('dialog'),/T307X|L07/)
  await p.emulateMedia({media:'screen'});await modal('关闭')
  await p.check('#qTable .qChoice')
  await click('批量分派')
  await p.selectOption('#qualityForm [name=account]','owner')
  await fill({assignee:'维护组',acceptance:'仅返回正确状态。'})
  await modal('保存分派')
  await wait('#qTable :text("维护组")')
  await click('工作台');await wait('#charts .kpi')
  await p.locator('.kpi').nth(1).click();await wait('#table :text("回执试点")')
  await board();await click('登记构建变更')
  await fill({note:'图书馆 4.3.1，校正状态判据。'});await modal('登记变更')
  await wait('.qaPlan :text("未测")')
  state='可领取'
  await p.check('#qTable .qChoice');await click('批量复测')
  await p.check('dialog[open] #qualityForm [name=approved]');await modal('确认运行')
  await wait('#qReport :text("复测通过")')
  await board();await wait('#qTable :text("待验收")')
  await p.locator('.qaPlan summary').first().click()
  await click('回归本组 1 项')
  await p.check('dialog[open] #qualityForm [name=approved]');await modal('确认运行')
  await wait('.agentRows tbody tr')
  await board();await wait('#quality .qDecision :text("必测通过 1 / 1")')
  await shot('rerun')
  assert.equal(calls,3);assert.deepEqual(errors,[])
  console.log('V4.3 feedback, state conflict, summary export, assignment, batch retest and plan replay OK')
 }finally{server.close()}
}
