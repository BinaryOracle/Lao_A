'use strict';
const $=id=>document.getElementById(id)
const safe=x=>String(x??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const fmt=(n,d=1)=>Number.isFinite(n)?n.toFixed(d):'—'
const pct=n=>n==null?'—':fmt(n)+'%'
const change=(n,unit='%',d=2)=>n==null?'—':`<b class="${n>0?'up':n<0?'down':''}">${n>0?'+':''}${fmt(n,d)}${unit}</b>`
const clock=t=>t?t.replace('T',' ').slice(0,19):'—'
const table=(heads,rows)=>`<div class="scroll"><table><thead><tr>${heads.map(s=>'<th>'+s+'</th>').join('')}</tr></thead><tbody>${rows.map(row=>'<tr>'+row.map(c=>'<td>'+c+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`
const metric=(name,value,detail)=>`<div><small>${name}</small><div class="large">${value}</div><small>${detail}</small></div>`
const delta=n=>`<span>${change(n,'',1)}</span>`
let plot,chartLoading=false
function loadChart(){
 if(chartLoading)return
 chartLoading=true
 const lib=document.createElement('script')
 lib.src='echarts.min.js'
 lib.onload=()=>{
  plot=echarts.init($('plot'))
  if(data?.market)chart(data.market)
  window.intra?.chartReady()
  drawFrozen()
 }
 lib.onerror=()=>{
  chartLoading=false
  $('plot').textContent='图表暂时不可用，点击上方时间范围重试。'
 }
 document.head.append(lib)
}
let allThemes=false
let data,range='days',mode='events',filter='全部',loading=false,posting=false,timer,notice='',deepNotice='',accepted=0,stateTag=''
let deepIssued, frozen, frozenChart, frozenRequest=0
function updateControls(s){
 const busy=posting||!s?.market||s.busy||s.refresh||s.manualUsed>=12
 $('review').disabled=!!busy
 const available=!!s?.canAnalyze
 const live=s?.analysisMode==='盘中最新'
 const quota=s?.manualUsed>=12
 for(const id of ['intradayAI','deepRun'])$(id).disabled=!!busy||!available
 $('intradayAI').textContent=live?'盘中全面 AI 分析':'分析最近盘面'
 $('deepRun').textContent=live?'分析当前盘面':'分析最近快照'
 $('intradayAI').title=available?(live?'分析最新同步的盘中行情与分时':'分析最近一份完整行情与分时快照'):'等待同一时点的行情与分钟快照'
 const active=[s?.busy,s?.refresh].some(t=>t?.includes('盘中全面'))
 const usage='今日手动研判 '+(s?.manualUsed??0)+' / 12 次 · 全站共享'
 $('deepStatus').textContent=(active?'正在采集或分析快照，完成后自动更新。':
   quota?'今日手动研判额度已用完。':
   deepNotice?deepNotice:s?.modelError?.startsWith('盘中全面')?s.modelError+' ':
   available?(live?'使用最新同步快照，点击后立即分析。':'盘后使用最近一份完整快照，可点击分析。'):'等待完整行情与分时快照。')+' '+usage
 $('deepReport').setAttribute('aria-busy',String(active))
}
const emptyLine=text=>'<p class="fine deepEmpty">'+text+'</p>'
function signalFact(ev){
 if(!ev)return ''
 return `<small class="deepEvidence">${safe(ev.时间)} · ${safe(ev.信号)} · 5 分钟变化 ${safe(ev.甲)} ${change(ev.五分钟变化[0],'') }、${safe(ev.乙)} ${change(ev.五分钟变化[1],'')} 个百分点${ev.跟随数!=null?' · '+ev.跟随数+'/'+ev.可比数+' 只同伴走强':Number.isFinite(ev.相关系数)?' · 相关 '+fmt(ev.相关系数,2):''}</small>`
}
function deepReport(r){
 if(deepIssued===r?.issued)return
 deepIssued=r?.issued
 frozenRequest++
 frozen=null
 $('frozenPanel').hidden=true
 if(!r){$('deepReport').replaceChildren();return}
 const z=r.results
 $('deepReport').innerHTML=`
 <div class="deepSummary">
  <div class="deepStamp"><span>行情快照 ${safe(r.quote)}</span><span>采集 ${safe(clock(r.sample))}</span><span>生成 ${safe(clock(r.generated))}</span><span>${safe(r.model)} · 截面覆盖 ${safe(r.coverage)} / ${safe(r.lineCount)} 条</span></div>
  <h3>${safe(z.总览)}</h3><p>${safe(z.情绪阶段)}</p>
  <div class="deepMetrics">${r.metrics.map(([k,v,unit])=>metric(safe(k),fmt(v)+safe(unit),'')).join('')}</div>
 </div>
 <h3 class="deepHeading">板块周期与轮动</h3><div class="deepGrid">${z.板块研判.map(v=>`<article class="deepCard"><div class="deepCardHead"><b>${safe(v.板块)}</b><span>${safe(v.类别)}</span></div><p>${safe(v.判断)}</p><small>${safe(v.依据)}</small><dl><dt>确认</dt><dd>${safe(v.确认条件||'—')}</dd><dt>转弱</dt><dd>${safe(v.转弱条件||'—')}</dd></dl></article>`).join('')||emptyLine('暂未提炼出证据充分的板块变化。')}</div>
 <h3 class="deepHeading">值得回看的盘中节点</h3><div class="nodeTrail">${z.关键节点.map(v=>`<article><time>${safe(v.时间)}</time><div><b>${safe(v.节点)}</b> <small>${safe(v.板块)}</small><p>${safe(v.证据)}</p>${signalFact(v.筛选证据)}<small>${safe(v.解读)}</small></div></article>`).join('')||emptyLine('当前快照内未确认有足够证据的节点。')}</div>
 <h3 class="deepHeading">多标的分时组合</h3><div class="deepGrid">${z.分时组合.map((v,i)=>`<article class="deepCard"><div class="deepCardHead"><b>${safe(v.名称)}</b><span>${v.代码列表.length} 条曲线</span></div>
 <p>${v.曲线.map((name,j)=>`<span class="deepChip" style="--dot:${minuteColors[j]}">${safe(name)}</span>`).join('')}</p>
 <p>${safe(v.对比目的)}</p><small>${safe(v.观察点)}</small>${signalFact(v.筛选证据)}<button type="button" data-frozen="${i}">查看快照叠图 →</button></article>`).join('')||emptyLine('当前快照未找到证据充分的多标的组合。')}</div>
 <div class="deepGrid deepChecks"><article class="deepCard"><h3>接力与兑现风险</h3>${z.风险清单.map(v=>`<p><b>${safe(v.等级)} · ${safe(v.内容)}</b><br><small>${safe(v.证据)}</small></p>`).join('')||emptyLine('当前快照未提炼出需要单列的风险。')}</article>
 <article class="deepCard"><h3>接下来验证什么</h3>${z.后续观察.length?'<ol>'+z.后续观察.map(v=>'<li>'+safe(v)+'</li>').join('')+'</ol>':emptyLine('当前快照证据不足。')}</article></div>
 <p class="fine">固定板块和分时观察池为主要样本。规则信号以采集时可见数据生成，盘中尚未完成收盘复核。</p>`
}
function drawFrozen(){
 if(!frozen||$('frozenPanel').hidden)return
 if(!window.echarts){loadChart();return}
 const {plot,group}=frozen
 if(!frozenChart)frozenChart=echarts.init($('frozenPlot'))
 const {times,series}=plot
 const labels=times.slice()
 if(times.length>121)labels.splice(121,0,'午休')
 const ev=group.筛选证据
 frozenChart.setOption({animation:false,color:minuteColors,grid:{left:50,right:18,top:34,bottom:28},
   tooltip:{trigger:'axis',confine:true,renderMode:'richText',valueFormatter:v=>Number.isFinite(v)?v.toFixed(2)+'%':'—'},
   xAxis:{type:'category',data:labels,axisLabel:{hideOverlap:true,showMaxLabel:true,color:'#526d74',
    interval:Math.max(0,Math.ceil(labels.length/($('frozenPlot').clientWidth<520?4:9))-1)}},
   yAxis:{type:'value',scale:true,axisLabel:{formatter:'{value}%',color:'#526d74'},splitLine:{lineStyle:{color:'#e6eeeb'}}},
   series:group.代码列表.map((code,i)=>{
    const line=series[code],points=line.values.slice()
    if(times.length>121)points.splice(121,0,null)
    return {name:group.曲线[i],type:'line',data:points,showSymbol:times.length<3,connectNulls:false,
     lineStyle:{width:i===0?2.7:1.85,type:line.kind==='stock'?'solid':'dashed'},
     markLine:!i&&ev&&labels.includes(ev.时间)?{symbol:'none',silent:true,data:[{xAxis:ev.时间,
      label:{formatter:ev.时间,rotate:0,position:'insideEndTop'},lineStyle:{color:'#a66724'}}]}:undefined}
   })},true)
}
$('deepReport').onclick=async e=>{
 const b=e.target.closest('[data-frozen]')
 const r=data?.intradayAnalysis
 if(!b||!r)return
 const group=r.results.分时组合[+b.dataset.frozen]
 if(!group)return
 const req=++frozenRequest
 frozen=null
 frozenChart?.clear()
 $('frozenPanel').hidden=false
 $('frozenTitle').textContent=group.名称
 $('frozenStamp').textContent=r.quote+' 北京时间 · 较昨收涨跌幅'
 $('frozenStatus').textContent='正在读取固定快照…'
 $('followLive').disabled=true
 $('frozenLegend').replaceChildren()
 $('frozenPanel').scrollIntoView({block:'start'})
 try{
  const resp=await fetch('api/analysis-plot',{cache:'no-store',signal:AbortSignal.timeout(12000)})
  if(!resp.ok)throw Error()
  const plot=await resp.json()
  if(req!==frozenRequest)return
  if(plot.issued!==r.issued||plot.day+' '+plot.time!==r.quote||!plot.times?.length||!group.代码列表.every(k=>plot.series?.[k]))throw Error()
  frozen={plot,group}
  $('frozenLegend').innerHTML=group.曲线.map((v,i)=>`<span class="deepChip" style="--dot:${minuteColors[i]}">${safe(v)}</span>`).join('')
  $('frozenStatus').textContent='图中的最后一个时点与 AI 研判快照一致。'
  $('followLive').disabled=plot.day!==data?.market?.day
  drawFrozen()
  frozenChart?.resize()
 }catch{
  if(req===frozenRequest)$('frozenStatus').textContent='这份快照暂时无法读取，可同步看板后重试。'
 }
}
$('followLive').onclick=()=>{if(frozen)window.intra?.liveGroup(frozen.group.代码列表)}
new ResizeObserver(()=>frozenChart?.resize()).observe($('frozenPlot'))
function overview(x,latest){
 const m=x.market,w=x.wide,g=x.groups,y=g['昨日涨停'],f=g['今日炸板'].n,u=g['今日涨停'].n
 $('session').textContent=x.stage+'　'+x.day+' '+x.time+' 北京时间'
 $('stamp').textContent='行情采集于 '+clock(x.sample)+'　·　页面自动同步'
 $('title').textContent=m?`${x.previous} → ${m.node||m.phase}　${m.direction} · 第 ${m.streak} 天`:'集合竞价 · 等待开盘验证'
 $('tape').innerHTML=`<div class="ticker">${x.indices.map(([k,v,r])=>`<span>${safe(k)} ${fmt(v,2)} ${change(r)}</span>`).join('')}${x.amount==null?'':'<span>沪深成交 '+fmt(x.amount,0)+' 亿</span>'}</div>
 <div class="metrics">${m?
 metric('情绪分 · 较前收',fmt(m.cycle)+delta(m.change),`前收 ${fmt(m.cycle-m.change)} · 样本 ${m.n} 只`)+
 metric('赚钱效应 · 较前收',fmt(m.gain)+delta(m.gainDelta),`昨日强势股 ${pct(m.repeat)} 继续上涨`)+
 metric('亏钱效应 · 较前收',fmt(m.pain)+delta(m.painDelta),`昨日弱势股 ${pct(m.bleed)} 继续下跌`):
 metric('竞价高开',w.up,'相对前收')+metric('竞价低开',w.dn,'相对前收')+metric('昨日涨停开盘溢价',change(y.open),'按开盘价估算')}
 ${metric('上涨占比 · '+w.n+' 只',pct(w.share),`上涨 ${w.up}　下跌 ${w.dn}　中位 ${change(w.mid)}`)}</div>`
 $('brief').innerHTML=(x.auction?'按开盘价估算。连续竞价后再确认阶段和接力。':
 `<b>接力反馈</b>　昨涨停 ${y.n} 只，开盘溢价 ${change(y.open)}，开盘至今 ${change(y.intra)}，${y.sealed} 只晋级。今日涨停 ${u} 只，跌停 ${g['今日跌停'].n} 只，炸板 ${f} 只，炸板率 ${pct(f+u?100*f/(f+u):null)}。`)+
 (latest?`<p><b><a href="#ai">AI 研判</a> · ${safe(clock(latest.generated).slice(5,16))}</b>　${safe(latest.headline)}</p>`:'')
 marketFocus(x)
 chart(x)
 alerts(x)
}
function chart(x){
 if(!plot){loadChart();return}
 const daily=range==='days'
 const points=daily?x.history.concat(x.market?[x.market]:[]):x.trail.filter(v=>v.cycle!=null)
 const mobile=$('plot').clientWidth<500
 const labels=points.map(v=>daily?v.day.slice(5):v.time)
 plot.setOption({animation:false,tooltip:{trigger:'axis',confine:true,renderMode:'richText'},
   legend:{left:0,top:9,itemHeight:8,itemWidth:13,textStyle:{fontSize:11}},
   grid:{left:32,top:46,right:20,bottom:30},
   xAxis:{type:'category',data:labels,boundaryGap:points.length<2,axisTick:{show:false},
     axisLabel:{fontSize:11,hideOverlap:true,showMaxLabel:true,interval:Math.max(0,Math.ceil(labels.length/(mobile?4:8))-1)}},
   yAxis:{min:0,max:100,interval:25,type:'value',splitLine:{lineStyle:{color:'#e1eae6'}}},
   series:[['情绪','cycle','#285cad'],['赚钱','gain','#bf4435'],['亏钱','pain','#057959']].map(([name,k,color])=>({
    name,type:'line',color,showSymbol:points.length<=20,symbolSize:k==='cycle'?6:4,lineStyle:{width:k==='cycle'?3:1.8,type:k==='pain'?'dashed':'solid'},areaStyle:k==='cycle'?{color:new echarts.graphic.LinearGradient(0,0,0,1,[{offset:0,color:'#3378d530'},{offset:1,color:'#3378d500'}])}:undefined,data:points.map(v=>+fmt(v[k]))}))},true)
 const turns=points.filter((v,i)=>i===0||v.phase!==points[i-1].phase).slice(-4)
 $('caption').textContent=(daily?'阶段变化　':'日内有效采样 '+points.length+' 次　')+turns.map(v=>(daily?v.day.slice(5):v.time)+' '+v.phase).join(' → ')+
 (x.auction?'　竞价不计分。':!daily&&points.length<2?'　仅显示已采集的时点。':'')+'　分值为相对强弱，盘中与历史收盘比较。'
}
function stockAnchor(code,name){
 return /^\d{6}$/.test(code)?`<a class="company" href="龙虎榜.html?code=${code}">${safe(name)} ↗</a>`:safe(name)
}
function marketFocus(x){
 const by=k=>x.themes.filter(z=>z.category===k)
 const main=by('主线')[0],risk=x.themes.find(z=>z.tag==='龙头补跌')||by('前期热点')[0]
 const active=x.themes.find(z=>z.candidate?.name)||by('异动')[0]
 const mk=(name,z,hint)=>z?`<button data-theme="${safe(z.title)}"><span>${name}</span><strong>${safe(z.title)} ${change(z.ret)}</strong><small>${safe(hint)}<em>${z.nup}/${z.n} 上涨</em></small></button>`:
 `<div><span>${name}</span><strong>待确认</strong><small>暂无满足条件的板块</small></div>`
 $('leaders').innerHTML=x.auction?'':mk('主线',main,main?.tag)+mk(active?.candidate?.name?'接替观察':'异动',active,active?.candidate?.name||active?.tag)+mk('前期热点',risk,risk?.tag)
}
function alerts(x){
 const rows=mode==='events'?x.events:[...x.timeline].reverse()
 $('alerts').innerHTML=rows.map(z=>{
   const group=x.themes.find(t=>z.text.startsWith(t.title+' ·'))
   const label=group?.title||z.text.split(' · ')[0]
   const desc=z.text.includes(' · ')?z.text.slice(label.length+3):''
   const watch=z.id.startsWith('replace')||z.id.startsWith('main')
   return `<button class="event ${watch?'watch':''}" ${group?'data-theme="'+safe(group.title)+'"':'data-risk="true"'}><i></i><span><b>${safe(label)}</b>${desc?'<small>'+safe(desc)+'</small>':''}</span><time>${safe(z.time||'')}</time><span aria-hidden="true">›</span></button>`
 }).join('')||'<p>暂无符合规则的节点。</p>'
 $('alerts').insertAdjacentHTML('beforeend','<small>点击节点追溯板块或梯队，时间为系统首次观测时点。</small>')
}
function goTheme(name,code){
 const found=data.market.themes.find(z=>z.title===name)
 if(!found)return
 filter=found.category
 allThemes=false
 sectors(data.market)
 const row=[...$('themes').children].find(e=>e.dataset.key===name)
 if(!row)return
 row.open=true
 const target=code&&[...row.querySelectorAll('tr')].find(tr=>tr.lastElementChild.textContent===code)
 if(target)target.classList.add('located')
 ;(target||row).scrollIntoView({block:target?'center':'start'})
 row.querySelector('summary').focus({preventScroll:true})
}
function searchMarket(){
 const x=data?.market
 if(!x)return
 const q=$('term').value.toLowerCase().trim()
 const match=(...v)=>v.join(' ').toLowerCase().includes(q)
 const out=[],codes=new Set()
 for(const z of x.themes){
   if(match(z.title))out.push(`<button data-theme="${safe(z.title)}"><b>${safe(z.title)}</b><small>${safe(z.category)} · ${safe(z.phase)}</small>${change(z.ret)}</button>`)
   if(!q)continue
   for(const s of z.members){
     codes.add(s.code)
     if(match(s.code,s.name))out.push(`<button data-theme="${safe(z.title)}" data-member="${safe(s.code)}"><b>${safe(s.name)}</b><small>${safe(s.code)} · ${safe(z.title)}</small>${change(s.pct)}</button>`)
   }
 }
 if(q)for(const s of x.boardlist||[]){
  if(!codes.has(s.s)&&match(s.name,s.s))out.push(`<a href="龙虎榜.html?code=${encodeURIComponent(s.s)}"><b>${safe(s.name)}</b><small>${safe(s.s)} · 查询龙虎榜</small>${change(s.r)}</a>`)
 }
 $('matches').innerHTML='<p class="fine">板块成员与接力观察股 · '+out.length+' 项</p>'+out.join('')+'<a href="龙虎榜.html?q='+encodeURIComponent(q)+'#panel">继续在龙虎榜搜索 ↗</a>'
}
$('lookup').onclick=()=>{
 $('term').value=''
 $('finder').showModal()
 $('term').focus()
 searchMarket()
}
$('closeFinder').onclick=()=>$('finder').close()
$('term').oninput=searchMarket
$('finder').querySelector('form').onsubmit=e=>{
 e.preventDefault()
 $('matches').querySelector('button,a')?.click()
}
document.addEventListener('keydown',e=>{
 if(e.key==='/'&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&!$('finder').open&&!$('linePicker').open&&!e.target.matches('input,textarea')){
   e.preventDefault()
   $('lookup').click()
 }
})
document.addEventListener('click',e=>{
 const b=e.target.closest('button')
 if(!b||!data?.market)return
 if(b.dataset.theme){
  if($('finder').open)$('finder').close()
  goTheme(b.dataset.theme,b.dataset.member)
 }else if(b.dataset.risk){
  const detail=$('relay').querySelector('details')
  if(detail)detail.open=true
  $('risk').scrollIntoView()
 }else if(b.id==='showAll'){
  allThemes=!allThemes
  sectors(data.market)
  if(!allThemes)$('sector').scrollIntoView()
 }
})
const navLinks=[...document.querySelectorAll('.subnav a')]
function trackNav(){
 const active=navLinks.filter(a=>document.querySelector(a.hash).getBoundingClientRect().top<110).at(-1)||navLinks[0]
 if(!active.classList.contains('current')){
  for(const a of navLinks)a.classList.toggle('current',a===active)
  const nav=active.parentElement
  const box=active.getBoundingClientRect(),bounds=nav.getBoundingClientRect()
  if(box.left<bounds.left||box.right>bounds.right)nav.scrollLeft+=box.left-bounds.left-12
 }
}
window.addEventListener('scroll',trackNav,{passive:true})
function line(values){
 if(!values)return ''
 const pts=values.map((v,i)=>`${i*11},${28-v*.26}`).join(' ')
 return `<svg viewBox="0 0 100 30" role="img" aria-label="近十日热度 ${values.map(v=>fmt(v,0)).join('、')}"><path d="M0 15H100" stroke="#dbe5e1"/><polyline points="${pts}" stroke="#2867b0" stroke-width="2" fill="none"/></svg>`
}
function sectors(x){
 const sets=x.auction?['竞价']:['主线','活跃热点','异动','前期热点','观察']
 const list=k=>x.themes.filter(t=>k==='全部'||t.category===k)
 if(!sets.includes(filter))filter='全部'
 $('outline').innerHTML=sets.slice(0,4).map(k=>`<div><b>${k} · ${list(k).length}</b>${list(k).map(v=>safe(v.title)+' '+change(v.ret,'%',1)).join('　')||'暂无符合条件的组'}</div>`).join('')
 $('filters').innerHTML=['全部',...sets].map(k=>`<button data-filter="${k}" class="${k===filter?'on':''}">${k} ${list(k).length}</button>`).join('')
 const visible=list(filter)
 const count=filter==='全部'&&!allThemes?6:visible.length
 $('moreThemes').innerHTML=filter==='全部'&&visible.length>6?'<button id="showAll">'+(allThemes?'收起板块':'查看其余 '+(visible.length-6)+' 个板块')+'</button>':''
 $('themes').innerHTML=visible.slice(0,count).map(z=>{
   const c=z.candidate
   const hand=c?`原领涨股 ${safe(z.leader.name)}${z.leader.limit?'跌停':''}，${safe(c.state)}${c.name?' · '+safe(c.name)+' '+change(c.newR)+'，其余 '+c.peers+' 只中 '+c.followers+' 只上涨':''}。`:'未触发接替观察。'
   return `<details data-key="${safe(z.title)}"><summary class="sector">
    <div><strong>${safe(z.title)}</strong><span>${safe(z.category)}　${change(z.ret)}</span></div>
    <div>${z.previous?safe(z.previous)+' → ':''}${safe(z.phase)}<span>${safe(z.tag)}${z.streak?' · '+z.streak+' 天':''}</span></div>
    <div>${z.nup} / ${z.n} 上涨<span>中军 ${change(z.cap)}</span></div>
    <div>${safe(z.leader.name)} ${change(z.leader.pct)}<span>前十日领涨${z.leader.limit?' · 跌停':''}</span></div>
    <div>${c?safe(c.state):z.best?safe(z.best.name):'待观察'}<span>${c?safe(c.name||'尚无候选'):z.best?'当日最强 '+change(z.best.pct):'开盘价代理'}</span></div>
    <div>${line(z.series)}<span>热度 ${fmt(z.heat)} ${change(z.delta,'',1)}</span></div></summary>
    ${x.auction?'':`<p>${hand} 前五日领涨股相对中军的涨幅差为 ${change(z.gap,' 个百分点',1)}，中军同期 ${change(z.cap5)}。${safe(z.tags.join('、'))}</p>`}
    <button data-versus="${safe(z.title)}">对比板块、龙头与中军分时</button>
    ${table(['成员','角色','开盘','涨跌','代码'],[...z.members].sort((a,b)=>(b.pct??-100)-(a.pct??-100)).map(s=>[stockAnchor(s.code,s.name)+' <button class="minuteLink" data-tape="'+safe(s.code)+'" data-group="'+safe(z.title)+'">分时</button>',s.leader?'前十日领涨':s.cap?'中军':s.code===c?.new?'卡位候选':'组内',change(s.open),change(s.pct),safe(s.code)]))}
    </details>`
 }).join('')||'<p>当前没有符合条件的板块。</p>'
 const boards=x.context.boards||x.context.lastBoards
 $('outside').innerHTML='<p class="fine">领涨股按前十日累计涨幅选取，中军为剔除领涨后过去二十日平均成交额前三。小图为近十日热度，数字显示本次热度及较前收变化。固定分组允许交叉。</p>'+
 (boards?`<details data-key="outside"><summary>全市场概念与行业榜 · ${x.context.boards?"":"上次采样 "}${safe(boards.concepts[0]?.time)}　${boards.concepts.slice(0,3).map(v=>safe(v.name)+' '+change(v.pct)).join('　')}</summary><div class="cols">${['concepts','industries'].map((k,i)=>table([i?'行业':'概念','涨跌','涨 / 跌','领涨'],boards[k].map(v=>[safe(v.name),change(v.pct),safe(v.up)+' / '+safe(v.down),safe(v.leader)]))).join('')}</div></details>`:'<small>外部板块排行暂缺。</small>')
}
function risk(x){
 const g=x.groups,a=x.gaps
 $('relay').innerHTML='<h2>接力与断板</h2>'+
 table(['昨日梯队','数量','开盘','当前','开盘至今','封板','跌停'],['昨日涨停','昨日首板','昨日二板','昨日三板及以上','昨日炸板','昨日跌停'].map(k=>{
   const v=g[k]
   return [k,v.n,change(v.open),change(v.premium),change(v.intra),v.sealed,v.down]
 }))+
 `<small>沪深过滤风险警示股等后估算，共 ${x.count} 只。各梯队等权，盘中未封板仍可能回封。</small>
 <details data-key="ladder"><summary>前排与晋级明细 · ${x.ladder.length} 只</summary>${table(['股票','昨日','当前','涨跌','开盘至今'],x.ladder.map(s=>[stockAnchor(s.s,s.name)+' <button class="minuteLink" data-tape="'+safe(s.s)+'">分时</button>',s.y>0?s.y+' 板':'—',s.h?s.h+' 板':s.down?'跌停':s.failed?'炸板':'未封',change(s.r),change(s.intra)]))}</details>`
 $('gap').innerHTML='<h2>高开兑现风险</h2>'+(x.auction?'<p>连续竞价后再看承接。</p>':
 `<p>高开至少 3% 的 ${a.n} 只中，${a.negative} 只低于开盘价，${a.red} 只跌破前收，开盘至今平均 ${change(a.intra)}。</p>
 ${table(['回落靠前','高开','当前','开盘至今'],a.examples.filter(v=>v.intra<0).slice(0,5).map(v=>[safe(v.name),change(v.open),change(v.pct),change(v.intra)]))}
 <small>按高开幅度筛选，含风险警示股。结合消息发布时间检查是否有催化，价格本身无法证明利好兑现。</small>`)
}

function ai(s){
 const rows=s.history,r=rows[0],checked=rows.filter(z=>z.review)
 $('model').textContent=r?`${r.model} · ${clock(r.generated)} 生成`:'暂无研判'
 $('schedule').textContent=Object.entries(s.schedule).map(([k,v])=>k+' '+v).join('，')+'。交易日按北京时间运行，临近定时研判时合并节点。事件间隔至少 10 分钟，每天最多 8 次。手动间隔 1 分钟，每天最多 12 次。'+
 ' 今日已发起 '+s.used+' 次研判（含定时）。'
 if(!r){$('analysis').textContent='等待首份研判。';$('antiBias').replaceChildren();$('records').innerHTML='';return}
 const show=z=>Object.entries(z.text).map(([key,v])=>`<div><b>${safe(key)}</b>${safe(v)}</div>`).join('')
 const unit=z=>z.metric==='情绪分数'?' 分':'%'
 const base=z=>safe(z.metric)+' '+fmt(z.base,2)+unit(z)
 const test=z=>z.review?`${z.review.hit?'符合':'偏离'} · ${safe(z.review.actual)} ${fmt(z.review.value,2)}${unit(z)}　${safe(z.review.day)} ${safe(z.review.time)}`:z.expired?'缺少到期样本，跳过':'待验证'
 const stamp=z=>`行情 ${safe(z.quote)}　采集 ${safe(clock(z.sample))}　龙虎榜 ${z.board?safe(clock(z.board)):'无同期榜单'}　外部缺项 ${sources(z.missing)}`
 $('analysis').innerHTML=`<p class="fine">${safe(r.reason)}　${stamp(r)}</p>
 <div class="call">${base(r)} → <b>${safe(r.target)} · ${safe(r.prediction)}</b>　${test(r)}</div>
 <div class="notes">${show(r)}</div>
 ${rows[1]?'<p class="call"><b>上一份 · '+safe(clock(rows[1].generated))+'</b>　'+safe(rows[1].headline)+'　'+test(rows[1])+'</p>':''}`
 const scenarios=r.scenarioSignals
 const watchlist=Array.isArray(r.watchlist)?r.watchlist:null
 const tomorrow=r.target==='下一交易日收盘'
 const watchTitle=tomorrow?'明日重点观察标的':`${safe(r.target||'下一观察时点')}重点观察标的`
 const themeHistory=Object.fromEntries((r.facts?.观察组||[]).map(v=>[v.title,v.近十日阶段轨迹||[]]))
 const relationText=rel=>{
  const path=themeHistory[rel.板块]||[]
  const timeline=path.length?`<small class="phaseTrail">近十日阶段 ${path.map(x=>`${safe(x.day?.slice(5)||'')} ${safe(x.phase||'')}${x.tag?' · '+safe(x.tag):''}`).join(' → ')}</small>`:''
  return `<div>${safe(rel.板块)} · ${safe(rel.类别)} · ${safe(rel.前一阶段||'—')} → ${safe(rel.当前阶段||'—')} · 板块 ${change(rel.板块涨幅)} · 上涨 ${safe(rel.上涨家数??'—')}/${safe(rel.成分数??'—')} · 中军 ${change(rel.中军均值)}</div>${timeline}`
 }
 const factText=f=>`<p class="watchFacts">当日 ${change(f.当日涨幅)}　开盘 ${change(f.开盘涨幅)}　开盘至收盘 ${change(f.开盘至收盘)}　最高回撤 ${change(f.最高回撤)}</p>`
 const sourceText=f=>`${(f.板块关系||[]).length?'<ul class="watchRelations">'+f.板块关系.map(x=>'<li>'+relationText(x)+'</li>').join('')+'</ul>':''}
  ${(f.接力数据||[]).length?'<p class="watchFacts">接力数据 '+safe(JSON.stringify(f.接力数据))+'</p>':''}
  ${(f.其他线索||[]).length?'<p class="watchFacts">异动数据 '+safe(JSON.stringify(f.其他线索))+'</p>':''}`
 const watchRows=watchlist===null?'<p class="fine">这份历史研判没有保存 AI 明日观察清单。重新生成复盘后会提供逐只理由与验证条件。</p>':
  watchlist.length?`<div class="nextDayCards">${watchlist.map((v,i)=>`<article class="nextDayCard">
   <div class="nextDayHead"><span class="watchRank">${i+1}</span><div><b>${stockAnchor(v.代码,v.名称)}</b><small>${safe(v.代码)} · ${(v.板块与角色||[]).map(safe).join(' / ')||'综合观察'}</small></div><em>${safe(v.关注级别||'观察')}</em></div>
   <p class="watchLogic">${safe(v.逻辑判断)}</p>
   ${factText(v.事实||{})}
   ${(v.支持证据||[]).length?`<div class="watchEvidence"><b>支持证据</b><ul>${v.支持证据.map(x=>'<li>'+safe(x)+'</li>').join('')}</ul></div>`:''}
   <dl><dt>反证与矛盾</dt><dd>${safe(v.反证与矛盾||'—')}</dd><dt>${tomorrow?'明日观察点':'验证观察点'}</dt><dd>${safe(v.观察点||'—')}</dd><dt>撤销观察</dt><dd>${safe(v.撤销观察条件||'—')}</dd></dl>
   <details class="watchSource"><summary>查看板块与接力原始数据</summary>${sourceText(v.事实||{})}</details>
  </article>`).join('')}</div>${r.watchlistNote?`<p class="fine">${safe(r.watchlistNote)}</p>`:''}`:`<p class="nextDayEmpty">${safe(r.watchlistNote||'AI综合当日盘面后，没有找到证据足以支持该观察期重点关注的单只标的，因此留空。空清单也是判断结果。')}</p>`
 const watchLogic=r.text?.观察期判断逻辑?`<p class="nextDayLogic"><b>整体判断</b>${safe(r.text.观察期判断逻辑)}</p>`:''
 let auxiliary='<p class="fine">这份研判没有保存量化情景线索。</p>'
 if(scenarios){
  const renderSignals=(title,rows,kind,empty)=>`<div class="antiBiasColumn ${kind}"><h4>${title}</h4>${rows?.length?rows.map(v=>`<article class="antiBiasCard"><div class="antiBiasCardHead"><b>${safe(v.场景)}</b><span>${safe(v.状态||'待验证')}</span></div><small>${safe(v.板块)} · ${safe(v.标的)} · ${safe(v.性质)}</small><ul>${(v.证据||[]).map(x=>'<li>'+safe(x)+'</li>').join('')}</ul><dl><dt>确认条件</dt><dd>${safe(v.确认条件)}</dd><dt>失效条件</dt><dd>${safe(v.失效条件)}</dd></dl></article>`).join(''):emptyLine(empty)}</div>`
  const refs=scenarios.历史校准||[]
  auxiliary=`<div class="antiBiasGrid">${renderSignals('逆向机会量化线索',scenarios.逆向机会候选,'antiOpportunity','没有形成可供交叉验证的量化线索。')}${renderSignals('一致性转弱量化线索',scenarios.一致性兑现风险,'antiExit','没有足够广度或接力数据形成量化线索。')}</div><details class="antiBiasHistory"><summary>近两年历史校准与适用边界</summary><div>${refs.map(v=>`<article><b>${safe(v.标题)}</b><p>${safe(v.数据)}</p><small>${safe(v.口径)}</small></article>`).join('')}</div><p class="fine">历史统计和量化线索是辅助材料，不限定 AI 的观察名单，也不能解释成个股胜率或未来概率。样本选择、市场结构、涨跌停、T+1 和滑点都会影响实际表现。</p></details>`
 }
 $('antiBias').innerHTML=`<div class="antiBiasPanel"><div class="antiBiasIntro"><div><small class="eyebrow">AI 全盘综合判断 · 仅作观察，不构成买卖指令</small><h3>${watchTitle}</h3></div><p>模型根据当日盘面自行筛选并比较候选。每只标的同时展示支持证据、反证、观察期验证点和撤销观察条件。</p></div>${watchLogic}${watchRows}<details class="auxiliarySignals"><summary>查看量化情景线索与历史校准（辅助材料，不限定观察名单）</summary>${auxiliary}</details></div>`
 $('records').innerHTML=`<h3>研判复核 · 已验证 ${checked.length} 次，方向符合 ${checked.filter(z=>z.review.hit).length} 次</h3>
 <p class="fine">展示最近 100 次成功研判。同一时段的多次预测可能相关。相对基准变化达到 ±3 分或 ±3 个百分点记为转强或转弱，其余为持平。</p>
 ${rows.map((z,i)=>`<details data-key="${safe(z.issued)}"><summary>${safe(clock(z.generated).slice(5,16))}　${safe(z.reason)} · ${safe(z.target)} ${safe(z.prediction)}　${test(z)}</summary><small>${stamp(z)}　${base(z)}</small>${i?'<div class="notes">'+show(z)+'</div>':'<p>本次研判详见上方。</p>'}</details>`).join('')}`
}
function flow(b){
 const head='<div class="line"><h2>龙虎榜资金分歧</h2><a href="龙虎榜.html?tab=seats#panel">查看全部席位与涉及股票 ↗</a></div>'
 if(!b){$('flow').innerHTML=head+'<p>当前行情日的榜单尚未同步，可在明细页查看此前披露。</p>';return}
 const keys=['合计','机构专用','游资关联','股通']
 $('flow').innerHTML=head+`<p class="fine">行情日 ${safe(b.day)} · ${safe(clock(b.time))} 更新 · 单日榜 ${b.n} 只 · 披露净额（万元）</p>
 <div class="ticker">${keys.map(k=>'<span>'+k+' '+change(b.total[k],'',0)+'</span>').join('')}</div>
 ${table(['股票',...keys],b.picks.slice(0,6).map(s=>[`<a href="龙虎榜.html?code=${encodeURIComponent(s.code)}">${safe(s.name)}</a>`,...keys.map(k=>change(s[k],'',0))]))}
 <details data-key="seats"><summary>同日涉及多只股票的营业部</summary>${b.seats.map(v=>`<p>${safe(v.name)}　${change(v.net,' 万元')}<br><small>${safe(v.stocks)}</small></p>`).join('')||'暂无'}</details>
 <small>优先展示固定组入榜股。含单边记录，缺项用 — 表示。游资关联仅为历史标签，机构专用为匿名类别。</small>`
}
function sources(missing){
 const names={boards:'概念行业榜',world:'海外行情',news:'快讯',notices:'公告'}
 return missing?missing.map(k=>names[k]||'其他').join('、')||'无':'未记录'
}
function news(c){
 function link(z){
   const valid=/^https:\/\/(finance|data)\.eastmoney\.com\//.test(z.url)
   const text=`<small>${safe(z.time.slice(5,16))} ${z.tracked?'观察股':''}</small>${safe(z.title)}`
   return valid?`<a href="${safe(z.url)}" target="_blank" rel="noopener noreferrer">${text}</a>`:`<p>${text}</p>`
 }
 $('news').innerHTML=`<div class="line"><h2>外围与消息催化</h2><small>${safe(clock(c.time))} 采集 · 缺项 ${sources(c.missing)}</small></div>
 <div class="ticker">${(c.world||[]).map(z=>`<span>${safe(z.name)} ${change(z.pct)} <small>${safe(z.zone)} ${safe(z.time.slice(5))}</small></span>`).join('')}</div>
 <div class="cols">${['news','notices'].map((k,i)=>`<div><h3>${i?'重点公告':'市场快讯'}</h3><div class="feeds">${c[k]?.map(link).join('')||'暂缺'}</div></div>`).join('')}</div>
 <small>公告优先展示观察股，采样范围有限。消息按公开时间列示，盘后信息仅用于后续观察。</small>`
}
function render(s){
 const x=s.market
 updateControls(s)
 deepReport(s.intradayAnalysis)
 if(s.busy||s.refresh)accepted=0
 $('progress').textContent=[s.busy?'模型研判中 · '+s.busy:s.refresh,notice].filter(Boolean).join('　')
 $('errors').textContent=[s.error,s.modelError].filter(Boolean).join('　')
 if(!x){data=s;$('stamp').textContent='等待有效行情';return}
 window.intra?.sync(s)
 if(s.received===data?.received&&s.history[0]?.generated===data?.history[0]?.generated&&x.sample===data?.market?.sample&&s.busy===data?.busy&&s.intradayAnalysis?.issued===data?.intradayAnalysis?.issued)return
 const prev=data
 data=s
 const fresh=x.sample!==prev?.market?.sample||x.stage!==prev?.market?.stage
 const analysis=JSON.stringify(s.history)!==JSON.stringify(prev?.history)
 if(!fresh&&!analysis&&s.used===prev?.used&&x.context.time===prev?.market?.context.time&&x.board?.time===prev?.market?.board?.time)return
 const open=new Set([...document.querySelectorAll('details[open][data-key]')].map(d=>d.dataset.key))
 if(fresh||analysis)overview(x,s.history[0])
 if(fresh){sectors(x);risk(x)}
 if(analysis||s.used!==prev?.used)ai(s)
 if(!prev?.market||x.board?.time!==prev.market.board?.time)flow(x.board)
 if(x.context.time!==prev?.market?.context.time)news(x.context)
 document.querySelectorAll('details[data-key]').forEach(d=>d.open=open.has(d.dataset.key))
 if($('finder').open)searchMarket()
}
function tabs(id,key,fn){
 $(id).addEventListener('click',e=>{
   const v=e.target.dataset[key]
   if(!v||!data?.market)return
   $(id).querySelectorAll('button').forEach(b=>b.classList.toggle('on',b===e.target))
   fn(v,data.market)
 })
}
tabs('filters','filter',(v,x)=>{filter=v;allThemes=false;sectors(x)})
tabs('mode','mode',(v,x)=>{mode=v;alerts(x)})
tabs('range','range',(v,x)=>{range=v;chart(x)})
async function sync(manual=false){
 if(loading||posting)return
 loading=true
 if(manual)$('read').disabled=true
 clearTimeout(timer)
 try{
   const initial=window.firstState
   window.firstState=null
   const r=(initial&&await initial)||await fetch('api/state',{cache:'no-store',headers:stateTag?{'If-None-Match':stateTag}:{},signal:AbortSignal.timeout(12000)})
   if(r.status===304)return
   if(!r.ok)throw Error(String(r.status))
   stateTag=r.headers.get('ETag')||stateTag
   render(await r.json())
 }catch(e){
   $('errors').textContent='同步失败，显示上一次成功读取的数据。请检查网络连接后重试。'
   console.error(e)
 }finally{
   loading=false
   $('read').disabled=false
   updateControls(data)
   if(!document.hidden)timer=setTimeout(sync,data?.busy||data?.refresh||Date.now()<accepted?2500:20000)
 }
}
$('read').onclick=()=>{notice='';deepNotice='';sync(true)}
async function submitReview(intraday){
 posting=true
 updateControls(data)
 notice=''
 deepNotice=''
 $('progress').textContent='正在提交…'
 try{
   const r=await fetch(intraday?'api/analyze/intraday':'api/analyze',{method:'POST',
    headers:{'X-Lao-Action':intraday?'intraday':'review'},signal:AbortSignal.timeout(12000)})
   if(r.ok){
    accepted=Date.now()+30000
    if(intraday)$('deep').scrollIntoView({block:'start'})
   }else notice=(await r.json()).message||'未能提交'
 }catch{notice='未确认提交结果，请先同步看板。'}
 finally{
  posting=false
  if(intraday)deepNotice=notice
  await sync()
 }
}
$('review').onclick=()=>submitReview(false)
$('intradayAI').onclick=$('deepRun').onclick=()=>submitReview(true)
let lastWidth=0
new ResizeObserver(([entry])=>{
 const w=entry.contentRect.width
 if(w&&w!==lastWidth){lastWidth=w;plot?.resize()}
}).observe($('plot'))
document.addEventListener('visibilitychange',()=>{if(document.hidden)clearTimeout(timer);else sync()})
sync()
