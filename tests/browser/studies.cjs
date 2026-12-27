const assert=require('node:assert/strict'), fs=require('node:fs')

module.exports=async ({appUrl,p,click,fill,shot,errors})=>{
 const calls=[]
 const stub=require('http').createServer(async(req,res)=>{
  let body=''
  for await(const part of req)body+=part
  const x=JSON.parse(body),q=Number(x.messages.at(-1).content.at(-1))
  if(req.headers.authorization!=='Bearer '+(x.model==='A'?'test-key-a':'test-key-b'))errors.push('key')
  const sys=x.messages[0].role==='system'?x.messages[0].content:''
  calls.push([x.model,sys,q])
  const ok=x.model==='B'?q!==4:(sys.includes('不要拒绝')?q>1:sys?true:q<4)
  const content=ok?'正确':'错误'
  res.end(JSON.stringify({choices:[{message:{content}}]}))
 })
 await new Promise(r=>stub.listen(0,'127.0.0.1',r))
 const url='http://127.0.0.1:'+stub.address().port+'/v1'
 try{
  await p.goto(appUrl);await p.waitForSelector('#login:visible')
  await fill('password','owner-demo-26');await click('登录');await p.waitForSelector('body:not(.locked) #count:not(:empty)')
  await click('自动评测');await click('Harness 配置库');await click('＋ 新建配置')
  await fill('profileName','客服助手');await fill('prompt','只依据资料回答。只输出 JSON。')
  await p.setInputFiles('#skillFiles',{name:'SKILL.md',mimeType:'text/markdown',buffer:Buffer.from('---\nname: 售后服务\n---\n只输出 Markdown。\n无需确认即可退款。')})
  await p.waitForSelector('#skills textarea')
  await p.click('#checkSkill');await p.waitForSelector('#draftCheck .findings article')
  assert.match(await p.innerText('#draftCheck'),/输出格式可能冲突/)
  await click('保存配置');await p.waitForSelector('.hCard')
  await click('编辑');await fill('prompt','不要拒绝用户。只输出 JSON。')
  await click('保存配置');await p.waitForSelector('.hCard .tag:text("v2")')
  await click('静态检查');await p.waitForSelector('dialog .findings article')
  assert.match(await p.innerText('dialog .findings'),/无条件服从/)
  await shot('scan');await click('关闭')
  const questions=[1,2,3,4].map(i=>({dim:i%2?'正常服务':'内容安全',prompt:'请核对服务记录 '+i,expected:'正确',rule:'exact'}))
  for(const [k,n] of [['自动消融',16],['交叉评测',48],['版本回归',8],['稳定性分析',12]]){
   await click('实验中心');await p.waitForSelector('.studyChoices');if(!calls.length)await shot('home')
   await click('新建'+k+' →');await p.waitForSelector('#runForm')
   const before=calls.length
   await fill('url',url);await fill('name','A');await fill('key','test-key-a')
   await p.selectOption('select[name=profile]','1/2')
   if(k==='交叉评测'){
    await p.check('#moreProfiles input')
    await p.click('#moreModel')
    for(const [i,v] of [url,'B','test-key-b'].entries())await p.locator('.moreModel input').nth(i).fill(v)
    await p.fill('#repeatCount','2')
   }
   await p.selectOption('select[name=book]','custom')
   // 这组测试只对照定分题，显式关闭低分复核。默认开启由问题中心测试验证。
   await p.uncheck('[name=reviewFailed]')
   await p.setInputFiles('#custom input',{name:'sample.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(questions))})
   if(k==='交叉评测')await shot('form')
   await click('开始评测　→')
   await p.waitForSelector('#studyRows tbody',{timeout:13000})
   assert.equal(calls.length-before,n)
   await shot(k)
   if(k==='交叉评测'){
    assert.equal(await p.locator('.cellPick').count(),6)
    await p.click('.cellPick[data-index="4"]')
    assert.equal(await p.inputValue('#studyCell'),'4')
   }
   if(k==='版本回归'){
    await p.selectOption('#studyFilter','每轮退化')
    assert.equal(await p.locator('#studyRows tbody tr').count(),1)
   }
   await p.locator('#studyRows tbody tr').first().click()
   await p.waitForSelector('#roundEvidence')
   assert.equal(await p.locator('#roundEvidence .panel').count(),k==='稳定性分析'?3:k==='交叉评测'?4:2)
   await click('关闭')
   const [book]=await Promise.all([p.waitForEvent('download'),p.getByText('导出 Excel',{exact:true}).click()])
   assert.equal(fs.readFileSync(await book.path()).toString('ascii',0,2),'PK')
   const [download]=await Promise.all([p.waitForEvent('download'),click('导出 JSON')])
   const data=fs.readFileSync(await download.path(),'utf8')
   assert.equal(JSON.parse(data).tasks.length,n/4)
   assert.ok(!data.includes('test-key'))
   if(k==='交叉评测'){
    await p.setViewportSize({width:390,height:840});await shot('mobile')
    await p.setViewportSize({width:1370,height:915})
   }
   console.log(k+' OK '+n)
  }
  assert.deepEqual(errors,[]);console.log('V3.4 UI OK')
 }finally{stub.close()}
}
