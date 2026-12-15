const {chromium}=require("playwright"), path=require("path"), assert=require("node:assert/strict")
;(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_BIN||undefined})
 try{
 const page=await browser.newPage(),errors=[]
 page.on("pageerror",err=>errors.push(String(err)))
 page.setDefaultTimeout(6000)
 for(let width of [1360,390]){
  const click=s=>page.locator(s).first().click()
  const layout=async()=>assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
  await page.setViewportSize({width,height:940})
  await page.goto('file://'+path.resolve(process.argv[2]||'public','A股情绪与板块周期.html'))
  await click('a[href*="code=000158"]')
  await page.waitForSelector('dialog[open]')
  assert.match(await page.locator('#detailTitle').innerText(),/000158/)
  await click('#close')
  await layout()
  if(process.env.SCREEN_DIR)await page.screenshot({path:path.join(process.env.SCREEN_DIR,'board'+width+'.png')})
  await click('[data-tab=seats]')
  await click('[data-period="10"]')
  await page.fill('#query','机构专用')
  await click('#table .jump')
  assert.match(await page.locator('#body').innerText(),/单日榜/)
  await click('#body .jump')
  await click('#close')
  await click('[data-tab=themes]')
  assert.equal(await page.locator('#table tbody tr').count(),20)
  await click('#table .jump')
  await click('[data-tab=stock]')
  await page.selectOption('#scope','未上榜')
  await click('#table .jump')
  assert.match(await page.locator('#body').innerText(),/当日未上榜/)
  await click('#close')
  for(let i=0;i<10;i++){
   await page.selectOption('#date',String(i))
   await layout()
   assert.doesNotMatch(await page.locator('body').innerText(),/undefined|NaN/)
  }
  assert.equal(errors.length,0,errors.join('\n'))
  console.log(width,'passed')
 }
 }finally{await browser.close()}
})()
