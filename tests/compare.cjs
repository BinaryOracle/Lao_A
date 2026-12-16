// Run with a captured day and its matching /api/intraday response, or against a live URL.
const {chromium}=require('playwright')
const path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict')
const root=path.resolve(__dirname,'..')
;(async()=>{
 const local=!process.argv[2].startsWith('https:')
 const base=local?'https://test.invalid/lao-a/':process.argv[2]
 const fixture=local&&JSON.parse(fs.readFileSync(process.argv[2]))
 const report=local&&JSON.parse(fs.readFileSync(process.argv[3]))
 if(local)fixture.intraday='initial'
 const browser=await chromium.launch({executablePath:process.env.CHROME_BIN,headless:true})
 try{
  for(const width of [1360,390]){
   const errors=[]
   const page=await browser.newPage({viewport:{width,height:900}})
   page.setDefaultTimeout(local?7500:25000)
   page.on('pageerror',e=>{errors.push(e.message);console.error(e.message)})
   page.on('request',r=>{if(r.method()==='POST')errors.push('Unexpected POST')})
   if(local)await page.route('https://test.invalid/**',async r=>{
    const f=new URL(r.request().url()).pathname.split('/').at(-1)
    if(f==='state')return r.fulfill({json:fixture})
    if(f==='intraday')return r.fulfill({json:report})
    if(f==='favicon.ico')return r.fulfill({status:204})
    await r.fulfill({path:path.join(root,f==='echarts.min.js'?'radar':'live',f||'live.html')})
   })
   const $=s=>page.locator(s).first()
   const click=async s=>$(s).click()
   const layout=async()=>assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true)
   const shot=async (id,s)=>{if(process.env.SCREEN_DIR)await $(s).screenshot({path:path.join(process.env.SCREEN_DIR,id+width+'.png')})}
   const wall=async()=>{
    await page.goto(base+'#heatmap',{waitUntil:'domcontentloaded'})
    await $('#themes .sector').waitFor()
    await click('[href="#heatmap"]')
    await $('#wall .tile svg').waitFor()
    await $('#overlayPlot canvas').waitFor({state:'attached'})
   }
   await wall()
   const keys=()=>page.locator('.tile').evaluateAll(els=>els.map(e=>e.dataset.k))
   const initial=await keys()
   assert.equal(initial.length,8)
   if(local)assert.deepEqual(initial,fixture.market.themes.slice(0,8).map(t=>'@'+t.title))
   assert.equal(await $('#wall').evaluate(el=>getComputedStyle(el).gridTemplateColumns.split(' ').length),width>980?4:2)
   await layout()
   await shot('wall','#heatmap')
   await shot('compare','#compare')
   const alt=await $('.tile select').evaluate(el=>el.options[10].value)
   await $('.tile select').selectOption(alt)
   assert.equal((await keys())[0],alt)
   await wall()
   assert.equal((await keys())[0],alt)
   await click('#wallAll')
   assert.equal(new Set(await keys()).size,20)
   await click('#wallReset')
   assert.equal((await keys()).length,8)
   await click('.mini')
   if(await $('#scanMode').isVisible()){
    await click('[data-scan="day"]')
    await $('[data-scan="day"].on').waitFor()
    await click('[data-scan="recent"]')
   }
   for(const text of ['板块与指数','个股与指数','板内卡位','龙头与中军','跨板龙头'])await click('[data-preset="'+text+'"]')
   if(await page.locator('.signal').count()){
    await click('.signal')
    assert.match(await $('#pairRead').innerText(),/\d\d:\d\d/)
   }
   const pick=async (index,code)=>{
    await click('[data-pick="'+index+'"]')
    await $('#lineSearch').fill(code)
    await click('[data-line="'+code+'"]')
   }
   await pick(0,'000158')
   await pick(1,'002685')
   assert.match(await $('#lineChoices').innerText(),/常山北明/)
   assert.match(await $('#lineChoices').innerText(),/华东重机/)
   await click('[data-period="30"]')
   await click('[data-base="start"]')
   if(local){
    fixture.intraday='next'
    await click('#read')
    await $('#read:enabled').waitFor()
    assert.match(await $('#lineChoices').innerText(),/常山北明/)
    await $('[data-base="start"].on').waitFor()
   }
   await click('[data-period="am"]')
   await click('[data-base="prior"]')
   await click('[data-pick="2"]')
   await click('[data-line=""]')
   await click('#themes summary')
   await click('[data-versus]')
   assert.match(await $('#lineChoices').innerText(),/中军/)
   await click('#themes details[open] [data-tape]')
   await layout()
   assert.doesNotMatch(await $('#compare').innerText(),/undefined|NaN|Infinity/)
   assert.deepEqual(errors,[])
   console.log(width,'OK',await $('#minClock').innerText(),(await $('#scanInfo').innerText()).slice(0,40))
   await page.close()
  }
 } finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
