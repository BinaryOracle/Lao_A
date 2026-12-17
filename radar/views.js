const filters=[
 ['昨日连板',x=>x.y>=2],['首板',x=>x.h===1],['连板',x=>x.h>1],['昨日首板',x=>x.y===1],['高位断板',x=>x.y>=2&&!x.h],['炸板未封',x=>x.failed],['分钟回封',x=>x.back],['跌停',x=>x.down],['跌停打开',x=>x.recover],['昨炸板',x=>x.y===0],['昨跌停',x=>x.y===-1],['低开或平开涨停',x=>x.open<=0&&x.h>0],['高开后跳水',x=>x.open>=3&&x.r<=-3],['高点回撤 ≥8%',x=>x.dd<=-8],['低点回升 ≥8%',x=>x.rise>=8],['成交 ≥50 亿',x=>x.amt>=50],['20cm 涨停',x=>x.h&&x.board===20]]
const cols=['名称','昨板','当前','涨跌幅','高开幅度','开盘至今','距高点','低点至今','成交亿','首次触板¹','末次到板¹']
const explain=x=>x.h?(x.h===1?'首板':x.h+' 连板')+(x.flat?' · 一字':x.back?' · 回封':''):x.down?'跌停':x.failed?'炸板':x.recover?'跌停打开':x.y>0?'未晋级':'未封板'
const yesterday=x=>x.y>0?x.y+' 板':x.y===0?'炸板':x.y===-1?'跌停':'—'
const stockList=()=>P.filter(filters[boardFilter][1]).sort((a,b)=>boardFilter===15?b.amt-a.amt:boardFilter===13?a.dd-b.dd:boardFilter===14?b.rise-a.rise:boardFilter===0||boardFilter===2?b.y-a.y||b.r-a.r:b.amt-a.amt)
const obsTime=()=>[...new Set(P.filter(x=>x.first).map(x=>x.observed||B.extra.clock[2].slice(0,4)))].sort().map(s=>s.slice(0,2)+':'+s.slice(2)).join('、')
function setStock(i){boardFilter=i;ladderList();window.lucide?.createIcons()}
function exportLadder(){excel([['代码',...cols],...stockList().map(x=>[x.s,x.name,yesterday(x),explain(x),x.r,x.open,x.intra,x.dd,x.rise,x.amt,x.first,x.h?x.lastSeal:''])],dates[L]+filters[boardFilter][0])}
function ladderList(){
 let list=stockList()
 $('tickerTabs').innerHTML=filters.map(([k,p],i)=>'<button onclick="setStock('+i+')" class="'+(boardFilter===i?'on':'')+'">'+k+' '+P.filter(p).length+'</button>').join('')
 $('stockTable').innerHTML=(list.length?table(cols,list.map(x=>[esc(x.name)+' '+small(x.s),yesterday(x),flag(explain(x),x.h?'升温':x.down?'退潮':'分歧'),paint(x.r),paint(x.open),paint(x.intra),paint(x.dd),paint(x.rise),fmt(x.amt,2),x.first||'—',x.h?(x.lastSeal||'—'):'—'])):note('这一时点没有符合条件的个股。'))+(board.partial?note('当前收盘档案只保留了部分梯队名单，名单与高度不完整。'): '')
}
function ladder(){
 let cap=P.length?Math.max(0,...P.map(x=>x.h)):null,broken=G.今日炸板.n,sealed=G.今日涨停.n,down=G.今日跌停.n
 let top=P.filter(x=>x.h===cap&&cap).map(x=>esc(x.name)),last=P.length?P.filter(x=>x.y===Math.max(...P.map(y=>y.y))):[]
 let path=Array.from({length:cap||0},(_,i)=>(cap||0)-i).map(j=>{
 let a=P.filter(x=>x.h===j)
 return '<div class="grade"><b>'+j+' 板 · '+a.length+'</b><div>'+(a.length?a.map(x=>'<span>'+esc(x.name)+small(x.flat?'一字':x.back?'回封':x.first||'')+'</span>').join(''):small('梯队空缺'))+'</div></div>'}).join('')
 let strong=G.昨日涨停,mid=G.昨日二板,low=G.昨日首板,high=G.昨日三板及以上
 let lines=['昨日涨停','昨日首板','昨日二板','昨日三板及以上','昨日炸板','昨日跌停','高位断板']
 let a=B.ai?.analysis
 $('main').innerHTML=head('接力梯队与日内风险',dates[L]+' '+B.tm+' · 沪深 '+shownCount(board.n)+' 只非 ST 等可比个股 · 按触及限价和快照价估算',false)+
 '<div class="metrics">'+metric(board.partial?'已知梯队高度':'当前最高板',cap==null?'—':cap+'<em>板</em>',top.join('、'))+metric('涨停 / 跌停',shownCount(sealed)+' / '+shownCount(down),'首板 '+shownCount(G.今日首板.n)+' · 连板 '+shownCount(sealed!=null&&G.今日首板.n!=null?sealed-G.今日首板.n:null))+metric('炸板未封占比',rto(broken,sealed!=null&&broken!=null?sealed+broken:null),shownCount(broken)+' 只未封 / '+shownCount(sealed!=null&&broken!=null?sealed+broken:null)+' 只触板')+metric('昨板开盘至今',paint(strong.intra),'相对昨收 '+pct(strong.premium))+'</div>'+
 '<div class="stateLine">'+sentence('高度变化','已知昨日高位股 '+last.map(x=>esc(x.name)+' '+x.y+' 板，今日'+explain(x)).join('、')+'。'+(board.partial?'收盘档案未保存完整梯队，无法核实全市场最高板。':'当前最高 '+top.join('、')+' '+shownCount(cap)+' 板。')+'跨题材高度变化并不等于同板块接替。')+
 sentence('低位与中位','首进二 '+shownCount(low.sealed)+'/'+shownCount(low.n)+'，二进三 '+shownCount(mid.sealed)+'/'+shownCount(mid.n)+'，昨三板及以上晋级 '+shownCount(high.sealed)+'/'+shownCount(high.n)+'。'+(mid.intra==null||low.intra==null?'开盘后均值缺失。':mid.intra<low.intra?'二板组开盘后更弱。':'首板组开盘后没有明显优势。'))+
 sentence('亏损集中区','昨二板中 '+shownCount(mid.heavy)+' 只跌幅达到 5%。昨日跌停股中 '+shownCount(G.昨日跌停.down)+' 只仍跌停。今日已有 '+P.filter(x=>x.back).length+' 只观察到分钟级回封。')+'</div>'+
 (a?'<p class="call">'+esc(a.接力与断板)+'</p>':'')+
 section('昨日持有与今日接力',table(['来源','样本','当前涨停','占比','均开幅度','对昨收均值','开盘至今均值','大跌 ≥5%','当前跌停'],lines.map(k=>{let g=G[k];return [k,shownCount(g.n),shownCount(g.sealed),rto(g.sealed,g.n),paint(g.open),paint(g.premium),paint(g.intra),shownCount(g.heavy),shownCount(g.down)]}))+note('昨日涨停分层按连续收盘涨停天数。高位断板指昨日 ≥2 板且当前未封，盘中可变化。开盘至今按开盘价等权计算，包含一字板，不能视为可成交收益。'))+
 section('今日连板梯队',path)+section('异动与风险名单','<div class="boardTabs" id="tickerTabs"></div><div id="stockTable"></div>'+note('¹ 分钟记录采集于 '+obsTime()+'。时间为可见分钟末价首次到板、最后一次回到涨停的时刻。分钟内开板和回封可能漏记。无时间表示没有采到有效分钟记录。高开后跳水要求开盘 ≥3% 且现跌 ≥3%。'),small('按所选范围导出'))+
 externalBoards()
 ladderList()
}
function earnings(){
 const r=wide(),m=M[day],rows=M.slice(...range())
 function bar(label,n,total,c){let known=n!=null&&total!=null&&Number(total)>0;return '<div class="ruler"><span>'+label+'</span><div class="bar"><i style="--per:'+(known?Math.max(0,Math.min(100,100*n/total)):0)+'%;--color:'+c+'"></i></div><strong>'+shownCount(n)+'</strong>'+small(rto(n,total))+'</div>'}
 $('main').innerHTML=head('赚钱效应与亏钱效应',dates[day]+' · '+at()+'　横向对比取'+(B.recent[dates[day]]?'沪深京近期':'沪深长样本')+' '+r.n+' 只，时间序列均使用沪深长样本')+compareMood()+
 '<div class="compare"><div>'+section('昨日涨幅 ≥5% 的 '+r.strong+' 只',bar('续涨',r.more,r.strong,'#c64739')+bar('再涨 ≥5%',r.double,r.strong,'#c64739')+bar('反跌 ≥5%',r.reverse,r.strong,'#0a765a')+bar('开盘后盈利',r.followW,r.strong,'#c64739')+'<p>隔夜持有均值 '+paint(r.earn)+'，开盘后均值 '+paint(r.follow)+'。</p>')+'</div><div>'+
 section('昨日跌幅 ≥5% 的 '+r.weak+' 只',bar('反弹',r.bounce,r.weak,'#c64739')+bar('续跌',r.sink,r.weak,'#0a765a')+bar('再跌 ≥5%',r.sink5,r.weak,'#0a765a')+'<p>对昨收均值 '+paint(r.weakR)+'，开盘后均值 '+paint(r.weakOpen)+'。</p>'+note('同一组合中的统计可以重叠。'))+'</div></div>'+
 '<div class="row gap"><h2>盈亏与接力的同步变化</h2>'+span()+'</div><div class="compare"><div><div class="flowchart" id="curve"></div></div><div><div class="flowchart" id="pay"></div></div></div>'+
 section('短线强弱的传导',table(['日期','阶段','上涨占比','昨强续涨','昨强大跌','昨弱续跌','开盘至今 ≥5% 跌幅','从高点回撤 ≥5%'],rows.slice(-30).reverse().map(x=>[x.day,flag(x.phase),fmt(x.share)+'%',rto(x.more,x.strong),rto(x.reverse,x.strong),rto(x.sink,x.weak),rto(x.intraLoss,x.n),rto(x.give,x.n)])))+
 section('阶段切换',timeline(M,7))
 emotion();paths('pay',rows,[['earn','昨强对昨收','#bf463a'],['follow','昨强开盘后','#285ab4'],['weakR','昨弱对昨收','#0b7b61']],{min:null,max:null,unit:'%',right:26})
}
function group(){
 let k=theme,r=now(k),s=B.cycle[k],z=B.handoffs.find(x=>x.i===day&&x.theme===k),caps=B.ts[k][day][6],rows=s.slice(...range()),codes=B.themes[k]
 let sorted=codes.slice().sort((a,b)=>(ret(b,day,1)??-99)-(ret(a,day,1)??-99))
 let links=keys.map((t,i)=>'<button class="'+(t===k?'on':'')+'" onclick="jump(keys['+i+'],day)">'+t+'</button>').join('')
 let data=sorted.map(c=>{let x=live()?P.find(y=>y.s===c):null;return [(live()?'<a style="color:#155949" href="龙虎榜.html?code='+c+'">'+esc(name(c))+' ↗</a>':name(c))+' '+small(c),c===r.leader?'昨十日领涨':caps.includes(c)?'容量中军':c===z?.new?'争位候选':c===r.best?'当日最强':'组员',paint(ret(c,day,1)),paint(ret(c,day,5)),paint(ret(c,day-1,10)),live()?x?explain(x):'—':'—']})
 $('main').innerHTML=head(k+' · '+r.phase+'第 '+r.streak+' 日',dates[day]+' · '+at()+'　'+r.category+'　'+(r.node||r.tag)+'　'+r.n+' 只有效样本')+
 '<div class="sectorLine">'+links+'</div><p class="summaryBand">'+diagnostic(r)+'</p>'+
 '<div class="metrics">'+metric('当日等权',paint(r.ret),'近五日 '+pct(r.five))+metric('上涨家数',r.nup+' / '+r.n,'大涨 '+r.w+' · 大跌 '+r.l)+metric(name(r.leader)+' · 前期领涨',paint(r.leadR),'昨收五日领先 '+fmt(r.gap,2)+' 个百分点')+metric('容量中军',paint(r.cap),caps.map(name).join('、'))+'</div>'+
 (z?handoff(z,true):'')+(live()&&k===keys[0]?candidate():'')+groupTape(k)+
 '<div class="intro"><div><div class="row"><h2>热度与跟涨面</h2>'+span()+'</div>'+stages(s)+'<div class="flowchart" id="activity"></div><h2>昨日确定的领涨股与中军</h2><div class="flowchart" id="leaders"></div>'+note('逐日按前收重新选择。两条线的成分可能变化。')+'</div><div><h2>最近节点</h2>'+timeline(s,7)+'</div></div>'+
 section('个股表现与分工',table(['股票','角色','当日','近五日','截至昨收十日','最新日状态'],data)+note('缺行情显示空值。个股角色按前一日数据确定。'))+section('该组历史更替观察',historyTable(B.handoffs.filter(x=>x.i<=day&&x.theme===k).slice(0,12)),go(6))
 drawGroupTape(k)
 paths('activity',rows,[['heat','板块热度','#2d57ad',3],['breadth','上涨占比 %','#ae602b']])
 paths('leaders',rows,[['leadR','前期领涨股','#bf4030'],['cap','容量中军','#1c5eac'],['ret','板块均值','#6c8584']],{min:null,max:null,unit:'%',right:26})
}
function candidate(){
 let x=B.extra.quotes['600797'],t=B.mins.find(x=>x[0]==='09:41'),n=B.mins.find(x=>x[0]==='11:30')
 if(!x||!t||!n||dates[L]!=='2026-12-15')return ''
 return '<p class="call"><b>常山北明尾盘与次日</b>　12 月 14 日 14:57 报 24.97 元，收盘 25.18 元，抬高 0.84%。当日三只中军平均下跌 6.54%，次日 09:41 常山北明已至跌停。尾盘成交价格上移没有消除板块分歧。</p><p class="call"><b>浙大网新的争位过程</b>　昨日三连板，今天以 '+fmt(x[6],2)+' 元涨停开盘。09:41 常山北明跌停时，浙大网新为 '+fmt(t[6],2)+' 元。午间 '+paint((n[6]/x[5]-1)*100)+'，'+(B.extra.previousQuote?.['600797']?'上一快照 '+B.extra.previousQuote['600797'][1].slice(8,10)+':'+B.extra.previousQuote['600797'][1].slice(10,12)+' 为 '+pct(B.extra.previousQuote['600797'][3])+'，':'')+B.tm+' 报 '+fmt(x[2],2)+' 元，'+paint(x[3])+'，从开盘算 '+paint((x[2]/x[6]-1)*100)+'。'+(x[3]<3?'已跌出 3% 的候选门槛。':'开盘已走强，无法据此断定由原龙头跌停触发。')+'</p>'
}
function historyTable(a){return a.length?table(['触发日','主题','原领涨股','候选','当时判断','后两日候选','后两日板块','检验'],a.map(z=>{
 let t=z.outcome?.end<=Math.min(day,B.endFull)?z.outcome:null
 return ['<button onclick="jump(keys['+keys.indexOf(z.theme)+'],'+z.i+')">'+dates[z.i]+'</button>',z.theme,name(z.old)+' '+paint(z.oldR),z.new?name(z.new)+' '+paint(z.newR):'—',flag(z.state),paint(t?.afterNew),paint(t?.group),t?.judge?flag(t.judge):!z.new?'无候选':'待观察']
})):note('当时尚无符合条件的记录。')}
function sample(){
 let m=M[day],seen=[],end=Math.min(day,B.endFull)
 let options=M.map((x,i)=>[i,Math.hypot(x.cycle-m.cycle,x.gain-m.gain,x.pain-m.pain,(x.change-m.change)*.8,(x.share-m.share)*.6)])
 .filter(([i])=>i+3<=end&&i<day&&M[i].phase===m.phase).sort((a,b)=>a[1]-b[1])
 for(let [i] of options)if(seen.length<12&&seen.every(j=>Math.abs(i-j)>=4))seen.push(i)
 return seen
}
function histRows(){return B.handoffs.filter(z=>z.counted&&z.i<=day&&(!historyFilter||historyFilter===1&&z.limit||historyFilter===2&&z.new||historyFilter===3&&z.theme===theme))}
function exportMatches(){excel([['日期','主题','原领涨股','当日涨跌','候选','当时状态','两日结果','候选两日%','板块两日%'],...histRows().map(z=>{let o=z.outcome?.end<=Math.min(day,B.endFull)?z.outcome:null;return [dates[z.i],z.theme,name(z.old),z.oldR,z.new?name(z.new):'',z.state,o?.judge,o?.afterNew,o?.group]}),...postBreakExport()],'卡位与补跌')}
function setHistory(i){historyFilter=i;render()}
function historyPage(){
 let a=sample(),m=M[day],b=histRows(),done=b.filter(z=>z.outcome?.end<=Math.min(day,B.endFull)),c=done.filter(z=>z.outcome.judge)
 let improve=a.filter(i=>M[i+1].cycle>M[i].cycle).length
 let t=['2026','2025'].map(y=>{let f=done.filter(z=>dates[z.i].startsWith(y)),k=c.filter(z=>dates[z.i].startsWith(y));return [y,f.length,k.length,k.filter(z=>z.outcome.judge==='确认接替').length,k.filter(z=>z.outcome.judge==='卡位失败').length,k.filter(z=>z.outcome.judge==='仅逆势独立').length,paint(med(f.map(z=>z.outcome.group))),paint(med(f.map(z=>z.outcome.afterOld)))]})
 $('main').innerHTML=head('同类情绪日与龙头更替复盘',dates[day]+' · '+at()+'　所选日及以前已知结果，固定观察池存在选择偏差')+
 '<p class="summaryBand">'+(a.length?'同为“'+m.phase+'”的 '+a.length+' 个相似日中，次日情绪回升 '+improve+' 次，三日后回升 '+a.filter(i=>M[i+3].cycle>M[i].cycle).length+' 次。次日昨强组的涨跌幅中位数 '+pct(med(a.map(i=>M[i+1].earn)))+'。':'历史对照暂不足。')+'盘中与历史收盘的强弱程度不完全可比。</p>'+
 postBreak()+section('市场情绪相似日',table(['日期','当日情绪','次日阶段','次日情绪变化','三日变化','次日昨强均值','次日再跌 ≥5% / 昨弱'],a.map(i=>['<button onclick="day='+i+';move(0)">'+dates[i]+'</button>',fmt(M[i].cycle),flag(M[i+1].phase),sig(M[i+1].change,1),sig(M[i+3].cycle-M[i].cycle,1),paint(M[i+1].earn),rto(M[i+1].sink5,M[i+1].weak)]))+note('同阶段按情绪、赚钱、亏钱、情绪变化和上涨占比的距离排序，最多取 12 个，样本相隔至少 4 个交易日。'))+
 section('原领涨股大跌，谁能接替？',table(['年份','满两日事件','有候选可评估','确认接替','卡位失败','仅逆势独立','板块两日中位','原领涨两日中位'],t)+note('同一主题三日内只计首次。结果从触发日收盘算至第二个交易日收盘，统计剔除未完成窗口。近跌停以历史涨跌幅推算。样本数小，不能当作实时胜率。')+historyTable(b),buttons([[0,'全部'],[1,'原领涨近跌停'],[2,'有候选'],[3,theme]],historyFilter,'setHistory'))
 drawPostBreak()
}
