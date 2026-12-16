'use strict';
const minuteColors=['#2560bc','#c34d12','#12877a','#8543b0','#ae356d','#65751e','#344963','#976a40']
const maxMinuteLines=minuteColors.length
// The home page owns state polling and the shared, lazily loaded ECharts library.
window.intra = (() => {
 const colors=minuteColors
 const typeNames={index:'指数',theme:'板块',stock:'个股',cap:'中军'}
 const wallKey='laoa.wall.v1'
 let report, market, desired, revision, pending, chart
 let pair=[], preset='', highlight=null, period='all', base='prior', picker=0, kind='全部'
 let manual=[], expanded=false, benchmark='sh000001'
 let watching=false, selected=false, scanMode='recent'
 const lines=()=>report.series
 const num=Number.isFinite
 const valid=c=>!!c&&Object.hasOwn(lines(),c)&&series(c).some(num)
 const idxs=()=>Object.keys(lines()).filter(k=>lines()[k].kind==='index')
 const name=k=>lines()[k]?.name||k
 const series=k=>lines()[k].values
 const value=(v,unit='%')=>num(v)?(v>0?'+':'')+v.toFixed(2)+unit:'—'
 const last=()=>report.times.length-1
 const group=k=>market.themes.filter(t=>t.members.some(s=>s.code===k))
 const tag=k=>{
   const l=lines()[k]
   if(l.kind!=='stock')return typeNames[l.kind]
   const t=group(k)
   return t.length?t.map(z=>z.title+(z.leader.code===k?' · 龙头':z.caps.some(v=>v.code===k)?' · 中军':'')).join(' / '):'接力观察'
 }
 const options=(ids,current)=>ids.map(k=>`<option value="${safe(k)}" ${k===current?'selected':''}>${safe(name(k))}</option>`).join('')
 const buttons=(id,key,current)=>$(id).querySelectorAll('button').forEach(b=>{
   b.classList.toggle('on',b.dataset[key]===current)
   b.setAttribute('aria-pressed',String(b.dataset[key]===current))
 })
 const readWall=()=>{
   try{
     const v=JSON.parse(localStorage.getItem(wallKey))
     if(Array.isArray(v?.manual))manual=v.manual.filter(k=>typeof k==='string').slice(0,20)
     if(typeof v?.benchmark==='string')benchmark=v.benchmark
   }catch{}
 }
 const saveWall=()=>{try{localStorage.setItem(wallKey,JSON.stringify({manual,benchmark}))}catch{}}
 readWall()
 // A small inline SVG per tile avoids running 20 chart engines and 20 resize listeners.
 function mini(code){
   const a=series(code), b=series(benchmark)
   const scale=Math.max(.35,...[...a,...b].filter(num).map(Math.abs))
   const y=v=>+(55-48*v/scale).toFixed(1)
   const x=i=>+(i/241*292).toFixed(1)
   const color=a[last()]<0?'#078563':'#d54a45'
   let shapes=''
   for(const [values,main] of [[b,false],[a,true]]){
     let start=-1, path=''
     const finish=end=>{
       if(!path)return
       if(main)shapes+=`<path d="${path} L${x(end)} 55 H${x(start)}Z" fill="${color}" opacity=".08"/>`
       shapes+=`<path d="${path}" fill="none" stroke="${main?color:'#72859a'}" stroke-width="${main?1.8:1.3}" ${main?'':'stroke-dasharray="4 3"'} stroke-linejoin="round" vector-effect="non-scaling-stroke"/>`
       path=''
     }
     for(let i=0;i<=last();i++){
       if(i===121||!num(values[i]))finish(i-1)
       if(!num(values[i]))continue
       if(!path)start=i
       path+=(path?'L':'M')+x(i)+' '+y(values[i])
     }
     finish(last())
   }
   const dot=num(a[last()])?`<circle cx="${x(last())}" cy="${y(a[last()])}" r="2.7" fill="${color}"/>`:''
   return `<svg viewBox="0 0 292 110" preserveAspectRatio="none" aria-hidden="true"><path d="M0 55H292 M146 0V110 M0 10H292 M0 100H292" stroke="#e4eae9" stroke-dasharray="3 3"/>${shapes}${dot}</svg>`
 }
 function ranked(){
   return market.themes.filter(t=>valid('@'+t.title)).map(t=>'@'+t.title)
 }
 function visibleWall(){
   const ranks=ranked(), keys=[...new Set([...manual.filter(k=>ranks.includes(k)),...ranks])]
   return expanded?keys:keys.slice(0,8)
 }
 function wall(){
   wallCursor(-1)
   const ids=ranked(), view=visibleWall()
   if(!idxs().includes(benchmark))benchmark=idxs()[0]
   $('wallIndex').innerHTML=options(idxs(),benchmark)
   $('wallAll').textContent=expanded?'收起至 8 个':'展开全部 '+ids.length+' 个'
   $('wallAll').disabled=ids.length<=8
   $('wallReset').disabled=!manual.length&&!expanded
   $('wallInfo').textContent=(manual.length?'自选排列':'热度排序')+' · '+report.day+' '+report.time+' · 等权涨跌幅，点击曲线放大对比'
   $('wall').innerHTML=view.map((k,i)=>{
     const z=market.themes.find(v=>v.title===name(k))
     const number=ids.indexOf(k)+1
     return `<article class="tile" data-k="${safe(k)}"><div class="tileTop"><span class="rank">${String(number).padStart(2,'0')}</span>
      <select data-slot="${i}" aria-label="替换第 ${i+1} 个板块">${options(ids,k)}</select>
      <span class="tilePrice">${change(series(k)[last()])}</span></div>
      <button class="mini" data-zoom="${safe(k)}" aria-label="放大${safe(name(k))}和${safe(name(benchmark))}分时">
      <span class="tileMeta">${safe(z.category)} · 热度 ${fmt(z.heat,0)}<span>${z.nup}/${z.n} 上涨</span></span>
      <span class="miniGraph">${mini(k)}<i></i></span>
      <span class="ticks"><span>09:30</span><span>午休</span><span>15:00</span></span>
      <span class="tileFoot"><span>龙头　${safe(z.leader.name)}</span>${change(z.leader.pct)}</span></button></article>`
   }).join('')
 }
 $('wall').addEventListener('change',e=>{
   const pos=Number(e.target.dataset.slot)
   if(!Number.isInteger(pos))return
   const view=visibleWall(), to=e.target.value, other=view.indexOf(to)
   if(other>=0)view[other]=view[pos]
   view[pos]=to
   manual=view
   saveWall()
   wall()
 })
 $('wallIndex').onchange=e=>{benchmark=e.target.value;saveWall();wall()}
 $('wallAll').onclick=()=>{if(report){expanded=!expanded;wall()}}
 $('wallReset').onclick=()=>{if(report){manual=[];expanded=false;saveWall();wall()}}
 let hoverMinute=-1
 function wallCursor(i){
   if(i===hoverMinute)return
   hoverMinute=i
   $('wall').style.setProperty('--cross',(100*i/241)+'%')
   $('wall').classList.toggle('tracking',i>=0)
   for(const tile of $('wall').children){
     const k=tile.dataset.k
     tile.querySelector('.tilePrice').innerHTML=change(series(k)[i<0?last():i])
     const ticks=tile.querySelector('.ticks span:nth-child(2)')
     ticks.textContent=i<0?'午休':report.times[i]||'未到时点'
   }
 }
 $('wall').onpointermove=e=>{
   const el=e.target.closest('.miniGraph')
   if(!el||e.pointerType==='touch')return wallCursor(-1)
   const box=el.getBoundingClientRect()
   wallCursor(Math.min(241,Math.max(0,Math.round((e.clientX-box.left)/box.width*241))))
 }
 $('wall').onpointerleave=()=>wallCursor(-1)
 function distinct(keys){
   return [...new Set(keys.filter(valid))].slice(0,maxMinuteLines)
 }
 function choose(keys,mode='',hit=null,scroll=false){
   const v=distinct(keys)
   if(v.length<2)return false
   pair=v
   preset=mode
   highlight=hit
   if(hit||scroll)period='all'
   if(hit)base='prior'
   selected=true
   draw()
   if(scroll)$('compare').scrollIntoView({block:'start'})
   return true
 }
 const signals=()=>!report.closed&&scanMode==='day'?report.highlights:report.events
 function recommend(mode){
   const list=signals().filter(e=>e.group===mode)
   const hit=mode==='跨板龙头'&&list.find(v=>v.label==='此消彼长')||list[0]
   if(hit)return choose([hit.a,hit.b,mode.includes('指数')?null:benchmark],mode,hit)
   const pool=market.themes.filter(t=>valid(t.leader.code))
   const a=mode==='板内卡位'&&pool.find(t=>valid(t.candidate?.new))||pool[0]
   if(!a)return
   const leader=a.leader.code
   const other=pool.find(t=>t.leader.code!==leader)?.leader.code
   const alt=[a.candidate?.new,a.best?.code,...a.members.map(z=>z.code)].find(c=>valid(c)&&c!==leader)
   const keys={'板块与指数':['@'+a.title,benchmark], '个股与指数':[leader,benchmark],
     '跨板龙头':[leader,other,benchmark], '板内卡位':[alt,leader,'@'+a.title],
     '龙头与中军':[leader,'#'+a.title,benchmark]}
   choose(keys[mode],mode)
 }
 function scan(){
   const type=$('scanFilter').value
   $('scanTitle').textContent=report.closed?'收盘精选':'盘中扫描'
   $('scanMode').hidden=report.closed
   buttons('scanMode','scan',scanMode)
   const items=signals().map((e,i)=>({...e,id:i})).filter(e=>type==='全部类型'||type===e.group||type===e.label)
   $('scanRows').innerHTML=items.map(e=>`<button class="signal ${highlight&&e.a===highlight.a&&e.b===highlight.b&&e.i===highlight.i?'chosen':''}" data-hit="${e.id}">
   <span><time>${report.times[e.i]}</time><strong class="${e.label==='此消彼长'?'split':e.label.includes('反超')?'crossed':''}">${safe(e.label)}</strong><small>${safe(e.group)}</small></span>
   <span><span>${safe(name(e.a))} ${change(e.da,'')}</span><span>${safe(name(e.b))} ${change(e.db,'')}</span></span></button>`).join('')||'<p class="fine">暂未发现符合该条件的组合。</p>'
   const focus=(report.focus||[]).slice(0,8).map(v=>v.name).filter(Boolean)
   $('scanInfo').textContent=`优先人气股 ${focus.join('、')||'等待焦点股池'} · 扫描 ${report.pairs} 组 · ${report.closed?'全天初筛 '+report.tested+' 次，复核后精选 '+report.events.length+' 组':scanMode==='day'?'当天较强信号，尚未收盘复核':'同组去重，近期优先'} · 数字为 5 分钟变化（百分点）。点击定位。`
 }
 $('scanMode').onclick=e=>{
   if(!e.target.dataset.scan)return
   scanMode=e.target.dataset.scan
   $('scanRows').scrollTop=0
   scan()
 }
 $('scanFilter').onchange=scan
 $('scanRows').onclick=e=>{
   const btn=e.target.closest('[data-hit]')
   if(!btn)return
   const h=signals()[+btn.dataset.hit]
   choose([h.a,h.b,h.group.includes('指数')?null:benchmark],h.group,h,innerWidth<940)
 }
 $('presets').onclick=e=>{
   if(e.target.dataset.preset){$("scanFilter").value="全部类型";recommend(e.target.dataset.preset)}
 }
 function choices(){
   $('lineChoices').innerHTML=pair.map((k,i)=>{
     return `<button data-pick="${i}" style="--stroke:${colors[i]}" aria-label="选择第 ${i+1} 条曲线">
     <span><i></i><b>${safe(name(k))}</b><em>⌄</em></span>
     <small>${safe(tag(k))}</small>${change(series(k)[last()])}</button>`
   }).join('')+(pair.length<maxMinuteLines?`<button class="addLine" data-pick="${pair.length}">＋ 添加标的<small>${pair.length} / ${maxMinuteLines} 条</small></button>`:'')
 }
 function pickerResults(){
   const q=$('lineSearch').value.trim().toLowerCase()
   const codes=Object.keys(lines()).filter(k=>valid(k)&&(kind==='全部'||typeNames[lines()[k].kind]===kind)&&
     (!q||(name(k)+' '+k+' '+tag(k)).toLowerCase().includes(q)))
   const priority=k=>({theme:0,index:1,cap:2,stock:3})[lines()[k].kind]
   codes.sort((a,b)=>priority(a)-priority(b))
   $('pickerList').innerHTML=(pair.length>2&&picker<pair.length&&!q?'<button type="button" data-line="">移除该曲线</button>':'')+
    codes.map(k=>`<button type="button" data-line="${safe(k)}" ${pair.includes(k)&&k!==pair[picker]?'disabled':''}><b>${safe(name(k))}</b><small>${safe(lines()[k].kind==='stock'?k+' · ':'')}${safe(tag(k))}</small>${change(series(k)[last()])}</button>`).join('')+
    (codes.length?'':'<p class="fine">未找到对应曲线，请尝试当前板块成员或接力观察股。</p>')
   $('pickerList').scrollTop=0
 }
 $('lineChoices').onclick=e=>{
   const b=e.target.closest('[data-pick]')
   if(!b)return
   picker=+b.dataset.pick
   kind='全部'
   $('lineSearch').value=''
   $('pickerTypes').innerHTML=['全部',...Object.values(typeNames)].map(k=>`<button data-type="${k}">${k}</button>`).join('')
   buttons('pickerTypes','type',kind)
   pickerResults()
   $('linePicker').showModal()
   $('lineSearch').focus()
 }
 $('pickerTypes').onclick=e=>{
   if(e.target.dataset.type){kind=e.target.dataset.type;buttons('pickerTypes','type',kind);pickerResults()}
 }
 $('pickerClose').onclick=()=>$('linePicker').close()
 $('lineSearch').oninput=pickerResults
 $('linePicker').querySelector('form').onsubmit=e=>{
   e.preventDefault()
   $('pickerList').querySelector('button:not(:disabled)')?.click()
 }
 $('pickerList').onclick=e=>{
   const b=e.target.closest('button')
   if(!b)return
   const keys=pair.slice()
   keys[picker]=b.dataset.line
   $('linePicker').close()
   choose(keys)
 }

 function bounds(){
   const right=last()
   if(period==='am')return [0,Math.min(120,right)]
   if(period==='pm')return [121,right]
   if(period==='30')return [Math.max(right>=121?121:0,right-30),right]
   return [0,right]
 }
 function measure(a,b,from,end){
   const dx=[], dy=[]
   let cross, same=0, moving=0
   for(let i=from;i<=end;i++){
     if(!num(a[i])||!num(b[i]))continue
     if(i===from||i===121||!num(a[i-1])||!num(b[i-1]))continue
     const x=a[i]-a[i-1],y=b[i]-b[i-1]
     dx.push(x);dy.push(y)
     if(x*y!==0){moving++;if(x*y>0)same++}
     if((a[i]-b[i])*(a[i-1]-b[i-1])<0)cross=report.times[i]
   }
   const mean=a=>a.reduce((p,c)=>p+c,0)/a.length
   let r=null
   if(dx.length>=10&&moving>=3){
     const ax=mean(dx),ay=mean(dy)
     const dot=(x,y,u,v)=>x.reduce((s,n,i)=>s+(n-u)*(y[i]-v),0)
     const denom=Math.sqrt(dot(dx,dx,ax,ax)*dot(dy,dy,ay,ay))
     if(denom>1e-10)r=dot(dx,dy,ax,ay)/denom
   }
   const gap=num(a[end])&&num(b[end])?a[end]-b[end]:null
   return [fmt(r,2),moving>=3?fmt(100*same/moving,0)+'%':'—',change(gap,''),cross||'—',dx.length]
 }
 function stats(from,end){
   const metrics=['区间相关','同向占比','末点差（百分点）','最近交叉']
   const rows=pair.slice(1).map(k=>[safe(name(k)),...measure(series(pair[0]),series(k),from,end)])
   const multi=rows.length>1
   $('pairStats').classList.toggle('multi',multi)
   $('pairStats').innerHTML=multi?table(['对比标的',...metrics,'样本数'],rows):
     metrics.map((k,i)=>`<span>${k}<strong>${rows[0][i+1]}</strong></span>`).join('')
   const e=highlight
   const msg=e?`<b>${report.times[e.i]} · ${safe(e.label)}</b>　${safe(e.theme)}　5 分钟内，${safe(name(e.a))} ${change(e.da,'')}、${safe(name(e.b))} ${change(e.db,'')} 个百分点。${num(e.corr)?'10 分钟相关 '+fmt(e.corr,2)+'。':e.followers+'/'+e.peers+' 只同伴走强。'}`:
     (preset?'该类型尚无入选信号，显示观察组合。':'')
   $('pairRead').innerHTML=msg+`<small>以首条曲线 ${safe(name(pair[0]))} 为参照 · ${multi?'每行单独计算。':'共同分钟变化样本 '+rows[0].at(-1)+' 组。'} 末点差为参照减该标的。${base==='start'?'区间归零只改变绘图基准。':''}</small>`
 }
 function plotLines(){
   if(!report||!pair.length||$('overlay').hidden)return
   const [from,end]=bounds()
   stats(from,end)
   if(!window.echarts){loadChart();return}
   if(!chart)chart=echarts.init($('overlayPlot'))
   const indexes=[]
   for(let i=from;i<=end;i++){
     if(i===121&&from<121)indexes.push(-1)
     indexes.push(i)
   }
   const start=indexes.find(i=>i>=0&&pair.every(k=>num(series(k)[i])))
   const labels=indexes.map(i=>i<0?'午休':report.times[i])
   const e=highlight, marks=[]
   if(e&&e.i>=from&&e.i<=end)marks.push({xAxis:report.times[e.i],lineStyle:{color:'#a66724'},label:{formatter:report.times[e.i]+' '+e.label,position:e.i>(from+end)/2?'insideEndBottom':'insideEndTop',color:'#895213',backgroundColor:'#fff5df',padding:4,rotate:0}})
   if(from<121&&end>=121)marks.push({xAxis:'午休',label:{show:false},lineStyle:{color:'#a6bab5'}})
   const unit=base==='start'?' 点':'%'
   chart.setOption({animation:false,color:colors,grid:{top:32,left:53,right:24,bottom:29},
    tooltip:{trigger:'axis',confine:true,renderMode:'richText',valueFormatter:v=>value(v,unit),axisPointer:{type:'line',lineStyle:{color:'#8faaa8'}}},
    xAxis:{type:'category',boundaryGap:labels.length===1,data:labels,axisTick:{show:false},axisLine:{onZero:false,lineStyle:{color:'#cfddd9'}},axisLabel:{color:'#607679',fontSize:11,hideOverlap:true,showMaxLabel:true,interval:Math.max(0,Math.ceil(labels.length/($('overlayPlot').clientWidth<500?4:8))-1)}},
    yAxis:{type:'value',scale:true,splitNumber:5,axisLabel:{formatter:v=>+v.toFixed(2)+unit,fontSize:11,color:'#526d74'},splitLine:{lineStyle:{color:'#e6eeeb'}}},
    series:pair.map((k,j)=>{
      const v=series(k)
      const values=indexes.map(i=>i<0||!num(v[i])?null:base==='prior'?v[i]:start===undefined||i<start?null:+(v[i]-v[start]).toFixed(3))
      const at=e?indexes.indexOf(e.i):-1
      return {name:name(k),type:'line',data:values,symbol:'circle',showSymbol:values.length<3,connectNulls:false,
       lineStyle:{width:j===0?2.6:1.85,type:lines()[k].kind==='stock'?'solid':'dashed'},
       markLine:j?undefined:{symbol:'none',silent:true,data:marks},
       markPoint:at>=0&&num(values[at])&&j<2?{symbol:'circle',symbolSize:9,itemStyle:{borderColor:'white',borderWidth:1.5},data:[{coord:[at,values[at]]}]}:undefined}
    })},true)
 }
 function draw(){
   if(!report||!pair.length)return
   buttons('presets','preset',preset)
   buttons('chartPeriod','period',period)
   buttons('chartBase','base',base)
   $('chartPeriod').querySelector('[data-period="pm"]').disabled=last()<121
   choices();scan();plotLines()
 }
 $('chartPeriod').onclick=e=>{if(e.target.dataset.period){period=e.target.dataset.period;draw()}}
 $('chartBase').onclick=e=>{if(e.target.dataset.base){base=e.target.dataset.base;draw()}}
 new ResizeObserver(()=>chart?.resize()).observe($('overlayPlot'))
 function openComparison(el){
   const z=el.dataset
   if(z.zoom)choose([z.zoom,benchmark,market.themes.find(t=>'@'+t.title===z.zoom)?.leader.code],'',null,true)
   if(z.versus){
     const t=market.themes.find(t=>t.title===z.versus)
     if(t)choose([t.leader.code,'#'+t.title,'@'+t.title],'',null,true)
   }
   if(z.tape){
     if(!valid(z.tape)){$('minStatus').textContent='该股票暂无同日分钟行情。';$('compare').scrollIntoView();return}
     choose([z.tape,z.group?'@'+z.group:benchmark,benchmark],'',null,true)
   }
 }
 let requestChoice, requestedCodes
 function liveGroup(codes){
   if(report){
     if(!choose(codes,'',null,true))$('minStatus').textContent='当前交易日不足两条对应曲线。可返回 AI 研判查看原快照。'
   }else{
     requestedCodes=codes
     watching=true
     fetchReport()
   }
   $('compare').scrollIntoView({block:'start'})
 }
 document.addEventListener('click',e=>{
   const el=e.target.closest('[data-zoom],[data-versus],[data-tape]')
   if(!el)return
   if(report)openComparison(el)
   else{requestChoice=el;$('compare').scrollIntoView();watching=true;fetchReport()}
 })
 function commentary(s){
   const review=report?.closed&&s.history.find(r=>r.quote===report.day+' 15:00'&&r.minuteReview)
   $('minReview').innerHTML=review?`<b>AI 盘后复核 · ${safe(clock(review.generated).slice(11,16))}</b>　${safe(review.text['节点与反证'])}`:''
 }
 function clear(text){
   report=revision=null
   pair=[];highlight=null;period='all';selected=false
   $('overlay').hidden=true
   $('wall').replaceChildren()
   $('minClock').textContent='按分钟更新'
   $('wallInfo').textContent=$('minStatus').textContent=text
   if($('linePicker').open)$('linePicker').close()
 }
 async function fetchReport(){
   if(!watching||pending||!desired?.market||!desired.intraday||desired.market.auction||document.hidden||revision===desired.intraday)return
   const snapshot=desired
   pending=true
   try{
     const r=await fetch('api/intraday',{cache:'no-store',signal:AbortSignal.timeout(12000)})
     if(!r.ok)throw Error()
     const next=await r.json()
     if(snapshot!==desired&&snapshot.intraday!==desired.intraday)return
     if(next.day!==desired.market.day||desired.market.auction||next.time>desired.market.time||!next.times?.length){
       $('minStatus').textContent='等待同一时点的分时数据。';return
     }
     const first=!report, wasClosed=report?.closed
     report=next; market=desired.market
     if(!idxs().length){clear("等待同日指数行情。");return}
     const gaps=ranked().filter(k=>series(k).some(v=>!num(v))).length
     $('minStatus').textContent=[next.time<market.time?'分钟数据落后于首页，等待补齐。':'',gaps?gaps+' 个板块有缺失分钟，缺口处不连线。':''].filter(Boolean).join(' ')
     $('overlay').hidden=false
     $('minClock').textContent=next.day+' '+next.time+' 北京时间 · '+(next.closed?'全日复核':'分钟采样')
     wall();commentary(desired)
     if(first||(!selected&&!wasClosed&&report.closed)||distinct(pair).length<2){
       scanMode=!next.closed&&!next.events.length?'day':'recent'
       const e=signals().find(h=>h.group==='跨板龙头'&&h.label==='此消彼长')||signals()[0]
       if(e)choose([e.a,e.b,e.group.includes('指数')?null:benchmark],e.group,e)
       else recommend('板块与指数')
       selected=false
     }else{
       pair=distinct(pair)
       if(!selected&&scanMode==="recent"&&next.events.length&&!highlight){
         const e=next.events[0]
         choose([e.a,e.b,e.group.includes('指数')?null:benchmark],e.group,e)
         selected=false
       }
       if(highlight)highlight=next.events.concat(next.highlights).find(e=>e.i===highlight.i&&e.a===highlight.a&&e.b===highlight.b)||null
       draw()
     }
     if(requestChoice){openComparison(requestChoice);requestChoice=null}
     if(requestedCodes){const codes=requestedCodes;requestedCodes=null;liveGroup(codes)}
     revision=snapshot.intraday
   }catch(err){
     $('minStatus').innerHTML='分时数据暂时不可用，稍后自动重试。 <button id="minRetry">立即重试</button>'
     $('minRetry').onclick=()=>{revision='';fetchReport()}
   }finally{
     pending=false
     if(desired?.intraday!==snapshot.intraday)fetchReport()
   }
 }
 function sync(s){
   desired=s
   if(report&&report.day!==s.market.day)clear('等待新交易日的分时数据。')
   if(s.market.auction||!s.intraday){
     clear(s.market.auction?'集合竞价期间暂不计算共振，等待连续交易。':'等待首批同日分钟行情。')
     return
   }
   if(report)commentary(s)
   fetchReport()
 }
 const observer=new IntersectionObserver(entries=>{
   for(const e of entries)e.target.dataset.near=e.isIntersecting?'yes':'no'
   watching=[$('heatmap'),$('compare')].some(el=>el.dataset.near==='yes')
   if(watching)fetchReport()
 },{rootMargin:'300px 0px'})
 observer.observe($('heatmap'));observer.observe($('compare'))
 if(data?.market)sync(data)
 return {sync,chartReady:plotLines,liveGroup}
})()
