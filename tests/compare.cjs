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
   const posts=[]
   let analysis=null
   let plotReads=0
   const page=await browser.newPage({viewport:{width,height:900}})
   page.setDefaultTimeout(local?7500:25000)
   page.on('pageerror',e=>{errors.push(e.message);console.error(e.message)})
   page.on('request',r=>{if(r.method()==='POST')posts.push(new URL(r.url()).pathname)})
   const stocks=local&&Object.keys(report.series).filter(k=>report.series[k].kind==='stock'&&
      Number.isFinite(report.series[k].values.at(-1))&&!['000158','002685'].includes(k)).slice(0,6)
   const snapshotCodes=local&&stocks.slice(0,4)
   if(local)await page.clock.setFixedTime(new Date('2026-12-16T15:26:05+08:00'))
   if(local)await page.route('https://test.invalid/**',async r=>{
    const f=new URL(r.request().url()).pathname.split('/').at(-1)
    if(f==='state')return r.fulfill({json:{...fixture,canAnalyze:true,analysisMode:'最近可用',manualUsed:analysis?1:0,intradayAnalysis:analysis}})
    if(f==='intraday')return r.fulfill({json:report})
    if(f==='analysis-plot'){
      plotReads++
      const {day,time,times}=report
      return r.fulfill({json:{issued:analysis.issued,day,time,times,
        series:Object.fromEntries(snapshotCodes.map(k=>[k,report.series[k]]))}})
    }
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
   if(local){
    await page.route('**/api/analyze/intraday',async r=>{
     assert.equal(r.request().headers()['x-lao-action'],'intraday')
     const quote=report.day+' '+report.time
    analysis={issued:quote+' 封存编号',quote,sample:quote,generated:quote,model:'gpt-6.3-astra',
      coverage:report.coverage,lineCount:report.lineCount,metrics:[['情绪分',51,'分']],
      results:{总览:'分时分歧扩散，接力等待确认',情绪阶段:'跌停反馈收敛',
        板块研判:[{板块:'测试板块',类别:'主线',判断:'分歧',依据:'中军强度减弱',确认条件:'中军回暖',转弱条件:'核心补跌'}],
        关键节点:[],分时组合:[{名称:'四股同屏',代码列表:snapshotCodes,曲线:snapshotCodes.map(k=>report.series[k].name),
          对比目的:'观察龙头与跟随股变化',观察点:'比较分时先后顺序'}],风险清单:[],后续观察:['观察板块跟随']}}
     await r.fulfill({status:202,json:{message:'已提交'}})
    })
    assert.deepEqual(posts,[])
    await click('#intradayAI')
    assert.equal(await $('#intradayAI').innerText(),'分析最近盘面')
    await $('[data-frozen="0"]').waitFor()
    assert.deepEqual(posts,['/lao-a/api/analyze/intraday'])
    assert.equal(plotReads,0)
    await click('[data-frozen="0"]')
    await $('#frozenPlot canvas').waitFor({state:'attached'})
    assert.equal(await page.locator('#frozenLegend .deepChip').count(),4)
    assert.equal(plotReads,1)
    await layout()
    await shot('intraday-ai','#deep')
    await click('#followLive')
    assert.equal(await page.locator('#pairStats tbody tr').count(),3)
    for(const code of [...stocks.slice(4),'000158','002685'])await pick(await page.locator('#lineChoices button').count()-1,code)
    assert.equal(await page.locator('#lineChoices button').count(),8)
    assert.equal(await page.locator('#lineChoices .addLine').count(),0)
    assert.equal(await page.locator('#pairStats tbody tr').count(),7)
    await click('[data-pick="7"]')
    await click('[data-line=""]')
    assert.equal(await page.locator('#pairStats tbody tr').count(),6)
   }else assert.deepEqual(posts,[])
   await layout()
   assert.doesNotMatch(await $('#compare').innerText(),/undefined|NaN|Infinity/)
   assert.deepEqual(errors,[])
   console.log(width,'OK',await $('#minClock').innerText(),(await $('#scanInfo').innerText()).slice(0,40))
   await page.close()
  }
 } finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
