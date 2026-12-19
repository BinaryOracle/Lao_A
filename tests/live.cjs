const {chromium}=require('playwright')
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path')
const root=path.resolve(__dirname,'..')
;(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_BIN||undefined})
 try{
  const fixture=JSON.parse(fs.readFileSync(process.argv[2]))
 if(fixture.history?.[0]){
  fixture.history[0].facts={观察组:(fixture.market.themes||[]).map(t=>({title:t.title,近十日阶段轨迹:[
   {day:'2026-12-16',phase:'分歧',tag:'高位分歧'},{day:'2026-12-17',phase:'修复',tag:'分歧回流'},
   {day:'2026-12-18',phase:t.phase,tag:t.tag}
  ]}))}
  fixture.history[0].historicalContext={历史校准:[{标题:'历史样本校准',数据:'仅为参考样本',口径:'独立统计'}],方法边界:'不按阈值生成买点、卖点或观察名单。'}
 }
  if(!process.argv[3])delete fixture.intraday
  const page=await browser.newPage()
  const errors=[]
  let posts=0
  page.on('pageerror',err=>errors.push(err.message))
  page.on('console',msg=>{if(msg.type()==='error')errors.push(msg.text().slice(0,150))})
  page.setDefaultTimeout(5000)
  await page.route('https://test.invalid/**',async route=>{
   const file=new URL(route.request().url()).pathname.split('/').at(-1)
   if(file==='intraday'&&process.argv[3])return route.fulfill({json:JSON.parse(fs.readFileSync(process.argv[3]))})
   if(file==='state')return route.fulfill({json:fixture})
   if(file==='analyze'){
    assert.equal(route.request().headers()['x-lao-action'],'review')
    posts++
    return route.fulfill({status:202,json:{message:'已受理'}})
   }
   if(file==='favicon.ico')return route.fulfill({status:204})
   return route.fulfill({path:path.join(root,file==='echarts.min.js'?'radar':'live',file||'live.html')})
  })
  for(const width of [1360,390]){
   await page.setViewportSize({width,height:930})
   const click=selector=>page.locator(selector).first().click()
   const layout=async()=>assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
   const before=posts
   await page.goto('https://test.invalid/lao-a/')
   await page.waitForSelector('#plot canvas')
   await page.waitForSelector('#themes .sector')
   await layout()
   if(process.env.SCREEN_DIR)await page.screenshot({path:path.join(process.env.SCREEN_DIR,'live'+width+'.png')})
   await click('#showAll')
   assert.equal(await page.locator('#themes .sector').count(),fixture.market.themes.length)
   await click('#lookup')
   await page.fill('#term','000158')
   await page.press('#term','Enter')
   assert.equal(await page.locator('#themes .located').count(),1)
   assert.match(await page.locator('#themes .located').innerText(),/000158/)
   await click('#leaders button')
   assert.equal(await page.locator('#themes details[open]').count(),1)
   await page.locator('#overview').scrollIntoViewIfNeeded()
   await click('[data-range=today]')
   await click('[data-mode=timeline]')
   await click('[data-filter="前期热点"]')
   await click('[data-filter="全部"]')
   await click('#themes summary')
   await layout()
   await click('#read')
   await page.waitForSelector('#read:enabled')
   assert.equal(posts,before)
   await click('#review')
   await page.waitForSelector('#review:enabled')
   assert.equal(posts,before+1)
   await click('#records summary')
   await layout()
   assert.equal(await page.locator('#analysis .notes>div').count(),Object.keys(fixture.history[0].text||{}).length)
   assert.match(await page.locator('#antiBias').innerText(),/下一交易日重点观察标的/)
   assert.match(await page.locator('#antiBias').innerText(),/AI 全盘综合判断/)
   if(fixture.history[0].watchlist){
    assert.match(await page.locator('#antiBias').innerText(),/竞价后相对指数强弱/)
    assert.match(await page.locator('#antiBias').innerText(),/核心持续低于开盘/)
    assert.equal(await page.locator('.nextDayCard').count(),1)
    await click('.watchSource summary')
    assert.match(await page.locator('.watchSource').innerText(),new RegExp((fixture.market.themes[0]?.title||'').replace(/[.*+?^${}()|[\]\\]/g,'\\$&')+'.*主线'))
    assert.match(await page.locator('.watchSource').innerText(),/近十日阶段.*分歧.*修复/)
   }
   assert.match(await page.locator('#antiBias').innerText(),/历史样本校准与方法边界（不预设买卖信号）/)
   assert.doesNotMatch(await page.locator('#antiBias').innerText(),/逆向机会量化线索|一致性转弱量化线索/)
   assert.doesNotMatch(await page.locator('body').innerText(),/undefined|NaN/)
   assert.deepEqual(errors,[])
   console.log(width,'passed')
  }
  fixture.history[0].watchlist=[]
  fixture.history[0].watchlistNote='AI综合后没有发现足够证据。'
  fixture.received='2026-12-19T09:00:00+08:00'
  await page.goto('https://test.invalid/lao-a/')
  await page.waitForSelector('.nextDayEmpty')
  assert.match(await page.locator('.nextDayEmpty').innerText(),/AI综合后没有发现足够证据/)
  assert.equal(await page.locator('.nextDayCard').count(),0)
  assert.deepEqual(errors,[])
  console.log('empty watchlist passed')
 }finally{await browser.close()}
})()
