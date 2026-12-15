'use strict'
const $=id=>document.getElementById(id), D=B.days, last=D.length-1
let archiveRequest,archiveReady=!B.archive,requestedAction=0
function loadPrior(){
 if(archiveReady)return Promise.resolve()
 if(!archiveRequest)archiveRequest=fetch(B.archive,{signal:AbortSignal.timeout(15000)})
  .then(r=>{if(!r.ok)throw Error('history');return r.json()})
  .then(previous=>{
   if(previous.length!==last||previous.some((d,i)=>d.day!==D[i].day))throw Error('dates')
   D.splice(0,last,...previous)
   archiveReady=true
  }).catch(e=>{archiveRequest=null;throw e})
 return archiveRequest
}
function withHistory(fn){
 if(archiveReady){fn();return}
 const token=++requestedAction
 $('archiveStatus').textContent='正在读取历史榜单…'
 loadPrior().then(()=>{
  if(token===requestedAction){$('archiveStatus').textContent='';fn()}
 }).catch(()=>{
  if(token!==requestedAction)return
  $('date').value=idx
  $('archiveStatus').textContent='历史榜单暂未载入，请点击重试'
  $('archiveStatus').onclick=()=>withHistory(fn)
 })
}
const inst='机构专用', hot='游资关联', daily='单日', special='投资者分类'
let idx=last, tab='stock', period=1, limit=60, links=[], drawerLinks=[]
const escapeHtml=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const opt=(x,label=x)=>'<option value="'+escapeHtml(x)+'">'+escapeHtml(label)+'</option>'
const range=()=>D.slice(Math.max(0,idx-period+1),idx+1)
const amount=(rs,side)=>rs.some(r=>r[side]!=null)?rs.reduce((s,r)=>s+(r[side]??0),0):null
const net=rs=>rs.length?(amount(rs,'b')||0)-(amount(rs,'s')||0):null
const partial=rs=>rs.some(r=>r.b==null||r.s==null)
const moneyFormat=new Intl.NumberFormat('zh-CN',{maximumFractionDigits:2,minimumFractionDigits:2})
const cash=(x,sign=false,star=false)=>x==null?'—':'<span class="'+(sign?(x>0?'up':x<0?'down':''):'')+'">'+(sign&&x>0?'+':'')+
 (Math.abs(x)>=1e10?(x/1e10).toFixed(2)+'亿':moneyFormat.format(x/1e6)+'万')+(star?'*':'')+'</span>'
const triple=rs=>[cash(amount(rs,'b')),cash(amount(rs,'s')),cash(net(rs),true,partial(rs))]
const cat=(rs,c)=>rs.filter(r=>r.cat===c)
const books=new WeakMap()
function bookFor(d){
 if(books.has(d))return books.get(d)
 const single=[],byCode=new Map(),singleByCode=new Map()
 for(const z of d.lists){
  if(!byCode.has(z.c))byCode.set(z.c,[])
  byCode.get(z.c).push(z)
  if(z.kind===daily){single.push(z);singleByCode.set(z.c,z)}
 }
 const book={single,byCode,singleByCode}
 books.set(d,book)
 return book
}
const singles=d=>bookFor(d).single
const allRows=(d,c)=>cat(singles(d).flatMap(z=>z.rows),c)
const summary=(s,v,n)=>'<div>'+s+'<strong>'+v+'</strong><small>'+n+'</small></div>'
const tip=x=>'<small>'+escapeHtml(x)+'</small>'
const chip=x=>'<span class="chip">'+escapeHtml(x)+'</span>'
const link=(fn,text,style='jump',drawer=false)=>{
 const arr=drawer?drawerLinks:links
 return '<button class="'+style+'" data-'+(drawer?'detail':'jump')+'="'+(arr.push(fn)-1)+'">'+text+'</button>'
}
const tbl=(head,rows,style="")=>rows.length?'<div class="scroll"><table class="'+style+'"><thead><tr>'+head.map(h=>'<th>'+h+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(c=>'<td>'+c+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>':'<p class="empty">该范围未找到相应披露，可更换日期或清除筛选。</p>'
const short=n=>n.replace(/证券股份有限公司|证券有限责任公司|证券有限公司|股份有限公司|有限责任公司/g,'').replace(/证券营业部$/,'')
const nums=['买入','卖出','披露净额']
function overview(){
 const d=D[idx], a=singles(d), n=new Set(d.lists.map(z=>z.c)).size
 $('stamp').textContent='数据采集 '+B.meta.asof.slice(0,16).replace('T',' ')+' 北京时间'
 const errors=d.warnings.slice()
 const now=new Date(Date.now()+8*3600000)
 if(idx===last&&now.toISOString().slice(0,10)>d.day&&now.getUTCDay()%6!==0&&now.getUTCHours()*60+now.getUTCMinutes()>=995)
  errors.push('截至 '+d.day+'，今日尚无已核验榜单。休市或数据延迟时保留上期。')
 if(!B.meta.labels)errors.push('历史关联名录暂缺')
 $('notice').textContent=errors.join(' · ')
 $('metrics').innerHTML=summary('当日上榜',n+' 只',d.raw+' 条原始记录 · '+a.length+' 只单日榜')+
 summary('近五日观察池',Object.keys(d.stocks).length+' 只',(Object.keys(d.stocks).length-n)+' 只当日未上榜')+
 [inst,hot].map(c=>{let r=allRows(d,c);return summary(c+' · 单日净额',cash(net(r),true,partial(r)),'买 '+cash(amount(r,'b'))+'　卖 '+cash(amount(r,'s')))}).join('')
 let days=D.slice(0,idx+1), vals=days.map(x=>x.totals||[inst,hot].map(c=>net(allRows(x,c))))
 let max=Math.max(1,...vals.flat().map(Math.abs))
 $('chart').innerHTML='<div class="chartrow"><small>交易日</small><strong>机构专用</strong><strong>游资关联</strong></div>'+days.map((x,i)=>'<div class="chartrow"><button class="'+(i===idx?'on':'')+'" data-day="'+i+'">'+x.day.slice(5)+'</button>'+vals[i].map(v=>'<div class="bar '+(v>=0?'up':'down')+'"><i style="'+(v>=0?'left':'right')+':50%;width:'+Math.abs(v)/max*50+'%"></i>'+cash(v,true)+'</div>').join('')+'</div>').join('')
 const cases=a.map(z=>({z,i:net(cat(z.rows,inst)),h:net(cat(z.rows,hot))}))
 const sorted=(key,arr=cases)=>arr.filter(x=>x[key]!=null).sort((x,y)=>Math.abs(y[key])-Math.abs(x[key]))
 const cards=[]
 function stockCard(title,x){
  if(!x)return
  cards.push(link(()=>stock(x.z.c),'<b>'+title+' · '+escapeHtml(x.z.n)+'</b>'+tip(x.z.c+'　'+(d.stocks[x.z.c][1]||d.stocks[x.z.c][2]||'其他上榜'))+'机构 '+cash(x.i,true)+'　游资关联 '+cash(x.h,true)+'　合计 '+cash(x.z.total[2],true),'focuslink'))
 }
 stockCard('机构净额绝对值最大',sorted('i')[0])
 stockCard('两类席位方向相反',sorted('h',cases.filter(x=>x.i*x.h<0))[0])
 let crossed=groupSeats([d]).filter(g=>[hot,'其他营业部'].includes(g.cat)&&g.codes.size>=2)
 crossed.forEach(g=>g.links=g.items.filter(x=>d.stocks[x.c][1]&&net([x])<0))
 let pick=crossed.filter(g=>g.links.length>=2).sort((x,y)=>net(x.links)-net(y.links))[0]
 if(pick)cards.push(link(()=>seat(pick.name,[d]),'<b>多股同向净卖 · '+escapeHtml(short(pick.name))+'</b>'+tip(pick.links.map(x=>x.n).join('、'))+'所列观察组股票合计 '+cash(net(pick.links),true,partial(pick.links)),'focuslink'))
 if(cards.length<3)stockCard('游资关联净额绝对值最大',sorted('h')[0])
 $('focus').innerHTML=cards.join('')||'<p>当日没有满足条件的单日榜。</p>'
 $('source').innerHTML='数据取自 <a target="_blank" rel="noopener" href="https://data.eastmoney.com/stock/tradedetail.html">东方财富交易公开信息</a>、涨停及炸板池，交易日取腾讯上证指数。'+(d.sz?'深交所公开索引已核对 '+d.sz+' 条。':'')+'机构汇总核对 '+d.instChecks+' 条。名录采集于 '+escapeHtml(B.meta.labels||'未知日期')+'。下方下载覆盖全部可见日期，席位汇总截至 '+D[last].day+'。'
}
const rowSearch=new WeakMap()
function rowMatches(r,z,n,g,h,query){
 if(!rowSearch.has(r))rowSearch.set(r,[z.c,n,g,h,r.name,r.tag,short(r.name)].join(' ').toLowerCase())
 return rowSearch.get(r).includes(query)
}
function groupSeats(days,theme='',query=''){
 const m=new Map()
 for(let d of days)for(let z of singles(d)){
  let [n,g,h]=d.stocks[z.c]
  if(theme&&theme!==g)continue
  for(let r of z.rows){
   if(query&&!rowMatches(r,z,n,g,h,query))continue
   if(!m.has(r.name))m.set(r.name,{name:r.name,cat:r.cat,tag:r.tag,items:[],dates:new Set(),codes:new Set()})
   let a=m.get(r.name)
   a.items.push({...r,c:z.c,n:z.n,d:d.day});a.codes.add(z.c);a.dates.add(d.day)
  }
 }
 return [...m.values()]
}
function resetFilters(){
 const items=tab==='stock'?['全部观察股','单日榜','仅累计或分类','未上榜','固定主题','近五日触板']:tab==='seats'?['全部类别',hot,inst,'股通','其他营业部','跨股营业部']:['固定主题']
 $('scope').innerHTML=items.map(x=>opt(x)).join('')
 $('scope').hidden=tab==='themes'
 const names=[...new Set(Object.values(D[idx].stocks).map(v=>v[1]).filter(Boolean))]
 $('group').innerHTML=opt('','全部主题')+names.map(x=>opt(x)).join('')
 $('group').hidden=tab==='themes'
 $('query').value=''
 $('query').placeholder=tab==='themes'?'搜索固定主题':'股票、代码、席位、历史标签'
 $('sort').innerHTML=(tab==='stock'?['重点优先','净买居前','净卖居前','机构净买','游资净买']:['净买居前','净卖居前','涉及股数']).map(x=>opt(x)).join('')
}
const openSeats=new Set()
const caret='<svg aria-hidden="true" width="16" height="16" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.9"><path d="m5 7.5 5 5 5-5"/></svg>'
let visibleSeats=[]

function seatRow(g,i){
 const names=[...new Map(g.items.map(x=>[x.c,x.n])).values()]
 const preview=escapeHtml(names.slice(0,2).join('、'))
 const extra=g.count>2?'<span class="extra">+'+(g.count-2)+'</span>':''
 const toggle='<button class="stock-toggle" data-seat="'+i+'" aria-expanded="false" aria-controls="holdings-'+i+'" aria-label="'+
   escapeHtml(short(g.name))+'，涉及股票 '+g.count+' 只"><span class="quantity">'+g.count+' 只</span><span class="preview">'+preview+'</span>'+extra+caret+'</button>'
 const tag='<span class="seat-kind'+(g.tag?' tagged':'')+'">'+escapeHtml(g.tag||g.cat)+'</span>'
 const name=link(()=>seat(g.name,range(),g.items),escapeHtml(short(g.name))+tag)
 const amounts=triple(g.items).map((val,k)=>'<span class="value" data-label="'+nums[k]+'">'+val+'</span>')
 return [name,'<span class="days">'+g.dates.size+' 天</span>',...amounts,toggle]
}

// A row per code. Retain every report in the amount totals and open the latest matching day.
function seatStocks(g){
 const stocks=new Map()
 for(const x of g.items){
  if(!stocks.has(x.c))stocks.set(x.c,[])
  stocks.get(x.c).push(x)
 }
 const list=[...stocks.values()].map(rows=>({
  rows,latest:rows[rows.length-1],days:new Set(rows.map(x=>x.d)).size,value:net(rows)
 })).sort((a,b)=>Math.abs(b.value)-Math.abs(a.value)||a.latest.c.localeCompare(b.latest.c))
 const max=Math.max(1,...list.map(s=>Math.abs(s.value)))
 const parts=list.map(({rows,latest,days,value})=>{
  const at=D.findIndex(v=>v.day===latest.d)
  const group=D[at].stocks[latest.c]
  const name='<button class="jump" data-stock="'+escapeHtml(latest.c)+'" data-at="'+at+'">'+
   escapeHtml(latest.n)+tip(latest.c+'　'+(group[1]||group[2]||''))+'</button>'
  const bar='<span aria-hidden="true" class="netbar"><i class="'+(value>=0?'up':'down')+'" style="width:'+
   Math.abs(value)/max*50+'%;'+(value>=0?'left':'right')+':50%"></i></span>'
  return [name,latest.d.slice(5)+' · '+days+' 天',...triple(rows),bar]
 })
 return '<div class="holdings"><div class="line"><strong>涉及股票 <em>'+list.length+' 只</em></strong>'+
  '<small>按净额绝对值排序 · 点击股票查看最近上榜明细</small></div>'+
  tbl(['股票 / 分组','最近上榜 · 天数',...nums,'净卖　 /　 净买'],parts,'breakdown')+'</div>'
}
function toggleStocks(button,show){
 const i=+button.dataset.seat, g=visibleSeats[i]
 const parent=button.closest('tr')
 let detail=$(button.getAttribute('aria-controls'))
 if(show&&!detail){
  detail=parent.parentNode.insertRow(parent.sectionRowIndex+1)
  detail.id=button.getAttribute('aria-controls')
  detail.className='stock-detail'
  const cell=detail.insertCell()
  cell.colSpan=parent.cells.length
  cell.innerHTML=seatStocks(g)
 }
 if(detail)detail.hidden=!show
 if(show)openSeats.add(g.name)
 else openSeats.delete(g.name)
 button.setAttribute('aria-expanded',String(show))
 parent.classList.toggle('is-open',show)
}

function panel(){
 const d=D[idx], query=$('query').value.trim().toLowerCase(), theme=$('group').value, scope=$('scope').value, order=$('sort').value
 document.querySelectorAll('[data-tab]').forEach(n=>{
  n.classList.toggle('on',n.dataset.tab===tab)
  n.setAttribute('aria-pressed',String(n.dataset.tab===tab))
 })
 $('panel').dataset.view=tab
 $('period').innerHTML=tab==='stock'?'':[1,3,5,10].map(n=>'<button data-period="'+n+'" aria-pressed="'+(period===n)+'" '+(n>idx+1?'disabled':'')+' class="'+(period===n?'on':'')+'">'+n+' 日</button>').join('')
 const days=range(), periodText=period===1?d.day:days[0].day+' 至 '+d.day
 let head, arr=[], render, context
 if(tab==='stock'){
  const book=bookFor(d).byCode
  for(let [c,[n,g,h,t]] of Object.entries(d.stocks)){
   let events=book.get(c)||[], first=events.find(z=>z.kind===daily), rs=first?.rows||[]
   if(theme&&g!==theme)continue
   if(scope==='单日榜'&&!first||scope==='仅累计或分类'&&(!events.length||first)||scope==='未上榜'&&events.length||scope==='固定主题'&&!g||scope==='近五日触板'&&!t.some(x=>/涨停|板/.test(x)))continue
   if(query&&![c,n,g,h,...events.flatMap(z=>z.rows.map(r=>r.name+r.tag+short(r.name)))].join(' ').toLowerCase().includes(query))continue
   arr.push({c,n,g,h,t,rs,events,first,net:net(rs),i:net(cat(rs,inst)),u:net(cat(rs,hot)),rank:(first?8:events.length?4:0)+(g?2:0)+(t.length?1:0)})
  }
  context='单日榜金额，点击股票看所有上榜原因、买卖名次和历史。累计及分类榜仅在明细列出。'
  head=['股票 / 分组','披露','涨跌幅',...nums,'机构净额','游资关联净额','股通净额']
  render=x=>[link(()=>stock(x.c),escapeHtml(x.n)+tip(x.c+'　'+(x.g||x.h||''))),[...new Set(x.events.map(z=>z.kind))].map(chip).join('')||'未上榜',x.events[0]?.pct!=null?Number(x.events[0].pct).toFixed(2)+'%':'—',...triple(x.rs),...[inst,hot,'股通'].map(k=>cash(net(cat(x.rs,k)),true,partial(cat(x.rs,k))))]
 }else if(tab==='seats'){
  arr=groupSeats(days,theme,query).filter(g=>scope==='全部类别'||g.cat===scope||scope==='跨股营业部'&&[hot,'其他营业部'].includes(g.cat)&&g.codes.size>1)
  arr.forEach(g=>{g.net=net(g.items);g.count=g.codes.size})
  head=['席位 / 标签','上榜天数',...nums,'涉及股票']
  context=periodText+' · 点席位查买卖，点股票列表展开'
  render=seatRow
 }else{
  const themes=new Map()
  for(let day of days)for(let [c,[n,g]] of Object.entries(day.stocks)){
   if(!g||!g.toLowerCase().includes(query))continue
   if(!themes.has(g))themes.set(g,{g,items:[],codes:new Set(),members:new Set()})
   const row=themes.get(g);row.members.add(c)
   const z=bookFor(day).singleByCode.get(c)
   if(z){row.items.push(...z.rows);row.codes.add(c)}
  }
  arr=[...themes.values()];arr.forEach(g=>{g.net=net(g.items);g.count=g.codes.size})
  head=['固定观察组','上榜 / 组内',...nums,'机构净额','游资关联净额','股通净额']
  context=periodText+' 单日榜。上榜股按代码去重，点击主题查看该组席位。'
  render=g=>[link(()=>{tab='seats';resetFilters();$('group').value=g.g;draw()},escapeHtml(g.g)),g.count+' / '+g.members.size,...triple(g.items),...[inst,hot,'股通'].map(k=>cash(net(cat(g.items,k)),true,partial(cat(g.items,k))))]
 }
 const key=order==='机构净买'?'i':order==='游资净买'?'u':order==='涉及股数'?'count':'net'
 arr.sort((a,b)=>order==='重点优先'?b.rank-a.rank||Math.abs(b.net)-Math.abs(a.net):a[key]==null||b[key]==null?Number(a[key]==null)-Number(b[key]==null):(order==='净卖居前'?1:-1)*(a[key]-b[key]))
 $('context').innerHTML='<b>'+arr.length+(tab==='seats'?' 个席位':tab==='stock'?' 只股票':' 个板块')+'</b>'+escapeHtml(context)
 const shown=arr.slice(0,limit)
 visibleSeats=tab==='seats'?shown:[]
 $('table').innerHTML=tbl(head,shown.map(render),tab==='seats'?'seats':'')
 $('table').querySelectorAll('[data-seat]').forEach(btn=>{
  const seat=visibleSeats[+btn.dataset.seat]
  if(openSeats.has(seat.name))toggleStocks(btn,true)
 })
 $('more').innerHTML=limit<arr.length?'<button id="expand">继续查看 '+Math.min(60,arr.length-limit)+' 项 · 剩余 '+(arr.length-limit)+'</button>':''
}
function dialog(title,html){
 $('detailTitle').textContent=title
 $('body').innerHTML=html
 if(!$('drawer').open)$('drawer').showModal()
 $('drawer').scrollTop=0
}
function stock(c,at=idx){
 if(!archiveReady)return withHistory(()=>stock(c,at))
 drawerLinks=[]
 const d=D[at], [n,g,h,t]=d.stocks[c], matches=d.lists.filter(z=>z.c===c).sort((a,b)=>(b.kind===daily)-(a.kind===daily))
 let html='<p>'+[d.day,g,h,...t].filter(Boolean).map(chip).join('')+'</p>'
 if(!matches.length)html+='<h3>当日未上榜</h3><p>未披露席位，无法计算净额。</p>'
 for(let z of matches){
  html+='<h3>'+z.kind+' · '+(z.kind===special?'分类项存在包含关系':('榜单净额 '+cash(z.total[2],true)))+'</h3><p>'+escapeHtml(z.reason.join(' / '))+'</p>'
  if(z.kind!==special)html+=tbl(['类别',...nums],[inst,hot,'股通','其他营业部'].map(k=>[k,...triple(cat(z.rows,k))]))
  html+=tbl(['席位全称 / 历史标签','买榜','卖榜',...nums],z.rows.map(r=>[z.kind===special?escapeHtml(r.name):link(()=>seat(r.name,D.slice(0,at+1)),escapeHtml(r.name)+tip(r.tag||r.cat),'jump',true),r.br||'—',r.sr||'—',...triple([r])]))
 }
 html+='<h3>此前及当日的单日榜</h3>'+tbl(['披露日',...nums,'机构净额','游资关联净额'],D.slice(0,at+1).reverse().flatMap((x,j)=>singles(x).filter(z=>z.c===c).map(z=>[link(()=>stock(c,at-j),x.day,'jump',true),...triple(z.rows),cash(net(cat(z.rows,inst)),true),cash(net(cat(z.rows,hot)),true)])))
 dialog(n+'　'+c,html+'<p>点击席位可查截至所选日期的单日榜。星号表示存在单边披露，机构专用按匿名记录展示。</p>')
}
function seat(name,days,items){
 drawerLinks=[]
 const rows=items||groupSeats(days).find(g=>g.name===name)?.items||[]
 const arr=rows.slice().sort((x,y)=>y.d.localeCompare(x.d))
 dialog(name,'<p>'+days[0].day+' 至 '+days[days.length-1].day+' · 单日榜 · '+escapeHtml(rows[0]?.tag||rows[0]?.cat||'')+'</p><h3>买入 '+cash(amount(rows,'b'))+'　卖出 '+cash(amount(rows,'s'))+'　披露净额 '+cash(net(rows),true,partial(rows))+'</h3>'+tbl(['股票','日期','买榜','卖榜',...nums],arr.map(x=>[link(()=>stock(x.c,D.findIndex(v=>v.day===x.d)),escapeHtml(x.n)+tip(x.c),'jump',true),x.d,x.br||'—',x.sr||'—',...triple([x])]))+'<p>机构专用为分类合计。营业部名称和历史标签不能识别具体交易账户。星号表示含单边披露。</p>')
}
let shownDay=-1, overviewLinkCount=0
function draw(more=false){
 cancelAnimationFrame(searchFrame)
 requestedAction++
 $('archiveStatus').textContent=''
 if(!more)limit=60
 if(shownDay!==idx){
  links=[]
  $('date').value=idx
  overview()
  overviewLinkCount=links.length
  shownDay=idx
 }else links.length=overviewLinkCount
 panel()
 $('table').removeAttribute('aria-busy')
}
function changeDay(i){
 if(i!==last&&!archiveReady)return withHistory(()=>changeDay(i))
 openSeats.clear()
 idx=i
 if(period>idx+1)period=1
 draw()
}
$('date').innerHTML=D.map((x,i)=>opt(i,x.day)).reverse().join('')
$('date').onchange=e=>changeDay(+e.target.value)
$('latest').onclick=()=>changeDay(last)
$('close').onclick=()=>$('drawer').close()
let searchFrame
$('query').oninput=()=>{
 cancelAnimationFrame(searchFrame)
 $('table').setAttribute('aria-busy','true')
 searchFrame=requestAnimationFrame(()=>draw())
}
for(const k of ['group','scope','sort'])$(k).onchange=()=>draw()
$('clear').onclick=()=>{openSeats.clear();resetFilters();period=1;draw()}
document.addEventListener('click',e=>{
 let b=e.target.closest('button')
 if(!b)return
 let t=b.dataset
 if(t.seat!=null)toggleStocks(b,b.getAttribute('aria-expanded')!=='true')
 else if(t.stock!=null)stock(t.stock,+t.at)
 else if(t.tab){openSeats.clear();tab=t.tab;resetFilters();draw()}
 else if(t.period){
  const apply=()=>{openSeats.clear();period=+t.period;draw()}
  if(+t.period===1)apply()
  else withHistory(apply)
 }
 else if(t.day!=null)changeDay(+t.day)
 else if(t.jump!=null)links[+t.jump]()
 else if(t.detail!=null)drawerLinks[+t.detail]()
 else if(b.id==='expand'){limit+=60;draw(true)}
})
const params=new URLSearchParams(location.search)
if(params.get('tab')==='seats')tab='seats'
resetFilters()
const requested=params.get('code')
if(params.get('q'))$('query').value=params.get('q')
draw()
if(requested&&/^\d{6}$/.test(requested)){
 withHistory(()=>{
  const at=D.findLastIndex(d=>d.stocks[requested])
  if(at>=0)stock(requested,at)
  else dialog(requested,'<p>最近可见的龙虎榜观察池中没有这只股票的记录。</p>')
 })
}
if(!archiveReady&&!navigator.connection?.saveData){
 const warm=()=>{if(!document.hidden)loadPrior().catch(()=>{})}
 if(window.requestIdleCallback)requestIdleCallback(warm,{timeout:1000})
 else setTimeout(warm,400)
}
