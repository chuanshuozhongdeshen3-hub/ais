const { chromium } = require('playwright')
const path = require('node:path')
const [suite, appUrl] = process.argv.slice(2)
const tests = {
  harness: require('./harness.cjs'),
  studies: require('./studies.cjs'),
  agent: require('./agent.cjs'),
  regression: require('./regression.cjs'),
  quality: require('./quality.cjs'),
  assurance: require('./assurance.cjs')
}

async function run() {
  const browser = await chromium.launch({headless:true, executablePath:process.env.CHROME_PATH || undefined})
  const p = await browser.newPage({viewport:{width:1370,height:915}})
  p.setDefaultTimeout(10000)
  const errors = []
  p.on('pageerror', err => { errors.push(err.message); console.error(err.stack) })
  const click = name => p.getByRole('button',{name,exact:true}).first().click()
  const fill = (name,value) => p.locator('[name="'+name+'"]:visible').fill(value)
  const shot = name => p.screenshot({path:path.join(process.env.ZH_SHOTS || path.join('.work','browser'),suite+'-'+name+'.png'),fullPage:true})
  try {
    await tests[suite]({appUrl,p,click,fill,shot,errors})
  } catch (error) {
    await shot('failed')
    throw error
  } finally {
    await browser.close()
  }
}
run().catch(error => { console.error(error); process.exitCode=1 })
