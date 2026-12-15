// Exercise web-only split loads, including rapid navigation on a slow network.
const {chromium}=require('playwright'),assert=require('node:assert/strict')
const path=require('node:path'),fs=require('node:fs')
const root=path.resolve(process.argv[2])
;(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME_BIN})
 try{
  const page=await browser.newPage()
  page.setDefaultTimeout(5500)
  const errors=[]
  page.on('pageerror',e=>{errors.push(e.message);console.error(e.message)})
  const base='https://test.invalid/'
  const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms))
  let failHistory=false
  await page.route(base+'**',async route=>{
   const name=decodeURIComponent(new URL(route.request().url()).pathname.slice(1))
   if(name.endsWith('.json')){
    if(name.startsWith('history-')&&failHistory)return route.fulfill({status:503})
    await delay(450)
   }
   if(name.endsWith('.js'))await delay(220)
   if(!fs.existsSync(path.join(root,name)))return route.fulfill({status:404})
   return route.fulfill({path:path.join(root,name)})
  })
  const click=selector=>page.locator(selector).first().click()
  const ready=()=>page.waitForFunction(()=>!document.querySelector('#table[aria-busy]'))
  for(const width of [1360,390]){
   await page.setViewportSize({width,height:940})
   await page.goto(base+'龙虎榜.html?tab=seats',{waitUntil:'domcontentloaded'})
   const previous=await page.evaluate(()=>D.slice(0,-1).map(d=>d.totals||[inst,hot].map(c=>net(allRows(d,c)))))
   await click('.stock-toggle')
   assert.equal(await page.locator('.stock-detail:visible [data-stock]').count(),5)
   await click('[data-period="10"]')
   await page.waitForSelector('[data-period="10"].on')
   await page.fill('#query','机构专用')
   await ready()
   await click('.stock-toggle')
   const stocks=page.locator('.stock-detail:visible [data-stock]')
   const codes=await stocks.evaluateAll(list=>list.map(e=>e.dataset.stock))
   assert.equal(new Set(codes).size,codes.length)
   assert.ok(codes.length>5)
   const chartCheck=await page.evaluate(()=>D.map(day=>[inst,hot].map(c=>net(allRows(day,c)))))
   assert.deepEqual(chartCheck.slice(0,-1),previous)
   assert.equal(chartCheck.length,10)
   await page.fill('#query',codes[0]);await ready()
   assert.equal(await stocks.count(),1)
   await stocks.first().click()
   await page.locator('dialog[open]').waitFor()
   await click('#close')
   await page.selectOption('#date','0')
   assert.ok(await page.locator('#context').innerText())
   await page.goto(base+'A股情绪与板块周期.html',{waitUntil:'domcontentloaded'})
   await page.waitForSelector('#main h1')
   await page.evaluate(()=>{move(1);move(4)})
   await page.waitForSelector('#main .text')
   await page.waitForFunction(()=>B.cycle[keys[0]][0]!=null)
   assert.equal(await page.evaluate(()=>tab),4)
   await page.evaluate(()=>move(0))
   await page.waitForSelector('#curve canvas')
   await click('[aria-label="前一日"]')
   assert.ok(await page.evaluate(()=>day===L-1))
   await click('[aria-label="后一日"]')
   for(let i=0;i<9;i++){
    await page.locator('#nav button').nth(i).click()
    await page.waitForFunction(n=>document.querySelectorAll('#nav button')[n].classList.contains('on'),i)
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
   }
   assert.deepEqual(errors,[])
   console.log(width,'10 board dates, filtered seat, fast switching, 9 research tabs OK')
  }
  failHistory=true
  await page.goto(base+'龙虎榜.html?tab=seats')
  await click('[data-period="10"]')
  await page.waitForFunction(()=>document.getElementById('archiveStatus').textContent.includes('重试'))
  await click('.stock-toggle')
  assert.equal(await page.locator('.stock-detail:visible [data-stock]').count(),5)
  failHistory=false
  await click('#archiveStatus')
  await page.waitForSelector('[data-period="10"].on')
  assert.deepEqual(errors,[])
  console.log('archive failure and recovery OK')
 }finally{await browser.close()}
})()
