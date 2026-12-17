const M=B.market,board=B.extra.board,G=board.groups,P=board.pool
const esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;')
const shownCount=x=>x==null||!Number.isFinite(Number(x))?'—':num(Number(x))
const rto=(n,d)=>n==null||d==null||!Number.isFinite(Number(n))||!Number.isFinite(Number(d))||!Number(d)?'—':fmt(100*n/d)+'%',small=t=>'<small>'+t+'</small>',note=t=>'<p class="note">'+t+'</p>'
const live=()=>day===L,wide=()=>B.recent[dates[day]]||M[day],short=i=>dates[i].slice(5).replace('-','/'),now=k=>B.cycle[k][day]
const color=s=>/主升|升温|加速|高潮|主线|确认接替/.test(s)?'#af3426':/退潮|弱势|冰点|失败|补跌|掉队/.test(s)?'#076b53':/启动|异动|修复/.test(s)?'#2855a5':/分歧|尝试|逆势|热点/.test(s)?'#925412':'#50666c'
const tone=s=>'--tone:'+color(s)+';--wash:'+color(s)+'14'
const flag=(s,c=s)=>'<span class="flag" style="'+tone(c)+'">'+esc(s)+'</span>'
const link=(k,i=day)=>'<button class="flatLink" onclick="jump(keys['+keys.indexOf(k)+'],'+i+')">'+k+icon('chevron-right')+'</button>'
const go=(i,label=tabs[i])=>'<button class="flatLink" onclick="move('+i+')">'+label+icon('arrow-up-right')+'</button>'
const section=(s,h,right='')=>'<section><div class="sectionHead"><h2>'+s+'</h2>'+right+'</div>'+h+'</section>'
const sentence=(h,t)=>'<div><h3>'+h+'</h3><p>'+t+'</p></div>'
const prior=(x,i=day)=>i?fmt(M[i-1][x],0)+' → ':''
const trend=(x)=>prior(x)+(live()&&B.noon?fmt(B.noon.market[x],0)+' → ':'')+fmt(M[day][x],0)
const series=(key,data)=>data.map(x=>x[key]==null?null:+fmt(x[key]))
const navOrder=[0,7,1,5,8,6,2,3,4]
tabs[8]='接力实证'
tabs[7]='接力与风险'
let boardFilter=0,view=0,historyFilter=0
function stages(a,n=5){
 let picks=[]
 for(let j=day;j>=0&&picks.length<n;j--)if(j===day||a[j].phase!==a[j+1].phase)picks.unshift(j)
 return '<div class="steps">'+picks.map(i=>'<button class="'+(i===day?'now':'')+'" style="'+tone(a[i].phase)+'" onclick="setDay('+i+')">'+short(i)+' <span>'+a[i].phase+'</span></button>').join(icon('chevron-right'))+'</div>'
}
function paths(id,data,lines,opts={}){
 let v=lines.map(([key,label,c,width])=>[label,series(key,data),{lineStyle:{width:width||2,color:c},itemStyle:{color:c},emphasis:{focus:'series'},symbol:'circle',symbolSize:6}])
 let chart=draw(id,data.map(r=>r.day),v,{min:0,max:100,date:true,...opts})
 let last=data.at(-1)
 chart.setOption({series:[{markPoint:{symbol:'circle',symbolSize:8,itemStyle:{color:lines[0][2]},label:{show:false},data:[{coord:[last.day,last[lines[0][0]]]}]}}]})
}
function emotion(){paths('curve',M.slice(...range()),[['cycle','情绪','#2b51a1',3],['gain','赚钱效应','#c14a3a'],['pain','亏钱效应','#0a8065']])}
function moneyText(a){
 return '昨涨 ≥5% 的 '+a.strong+' 只中，'+a.more+' 只续涨，'+a.reverse+' 只反跌 ≥5%。昨跌 ≥5% 的 '+a.weak+' 只中，'+a.sink5+' 只再跌 ≥5%。'
}
function diagnostic(r){
 if(r.tag==='龙头补跌')return name(r.leader)+' 补跌，中军均值 '+pct(r.cap)+'，'+r.l+' 只跌超或达 5%。先看中军能否止跌。'
 if(r.tag==='中军掉队')return name(r.leader)+' 仍涨，但中军均值 '+pct(r.cap)+'。前排与容量股走势背离。'
 if(r.bestR>=8&&r.breadth<50)return name(r.best)+' 领涨，但仅 '+r.nup+'/'+r.n+' 上涨，暂按个股异动处理。'
 if(r.phase==='退潮')return r.l+' 只跌幅达到 5%，中军 '+pct(r.cap)+'。回流需要上涨面和中军同时改善。'
 if(r.breadth>=60&&r.cap<0)return '上涨面已扩散，中军均值仍为 '+pct(r.cap)+'，留意 '+name(r.worst)+' 对容量股的拖累。'
 if(r.phase==='修复')return '最强为 '+name(r.best)+'，中军 '+pct(r.cap)+'。下一交易日仍有过半个股走强，才支持修复延续。'
 if(r.phase==='分歧')return '近五日 '+pct(r.five)+'，今日中位数 '+pct(r.median)+'。'+(r.ret>0&&r.breadth<50?'少数个股抬高了均值。':'关注强股能否重新带动中军。')
 if(r.phase==='主升'||r.phase==='加速')return name(r.leader)+' 近十日领先，今日 '+pct(r.leadR)+'。'+r.w+' 只涨幅达到 5%，中军 '+pct(r.cap)+'。'
 return '中军 '+pct(r.cap)+'，上涨 '+r.nup+'/'+r.n+'，最强为 '+name(r.best)+' '+pct(r.bestR)+'。'
}
function handoff(z,show=false){
 const r=B.cycle[z.theme][z.i],end=z.outcome&&z.outcome.end<=Math.min(day,B.endFull)?z.outcome:null
 return '<article class="event"><div class="row tight"><h3>'+link(z.theme,z.i)+' '+name(z.old)+(z.limit?(z.i===L?' 跌停':' 近跌停'):' 急跌')+' '+paint(z.oldR)+'</h3>'+flag(z.state)+'</div><p>'+(z.new?'<b>'+name(z.new)+'</b> '+paint(z.newR)+'，比原龙头强 '+fmt(z.edge,2)+' 个百分点。其余 '+z.peers+' 只中 '+z.followers+' 只上涨。'+(z.followers<2?'同组跟涨不足。':'仍要验证持续性。'):'同组暂无满足强度和成交额条件的候选。')+'</p>'+
 (show&&z.new?note('候选前三日 '+pct(z.three)+'，过去 20 日平均成交 '+fmt(z.amt,2)+' 亿元。'+(end?.judge?'后两日 '+pct(end.afterNew)+'，同组 '+pct(end.group)+'，检验结果为 '+end.judge+'。':'后两日需候选继续上涨、跑赢原龙头和板块，板块也要收涨，至少一天半数上涨。')):'')+'</article>'
}
function timeline(seq,n){
 let a=[];for(let j=day;j>=0&&a.length<n;j--)if(j===day||seq[j].node)a.push(j)
 return a.map(i=>{let r=seq[i];return '<button class="dayStep" onclick="setDay('+i+')"><span class="dateThin">'+short(i)+'</span>'+flag(r.node||r.phase,r.phase)+'　'+(r.heat!=null?paint(r.ret)+' · '+r.nup+'/'+r.n+' 上涨':'情绪 '+fmt(r.cycle,0)+' · 赚钱 '+fmt(r.gain,0)+' · 亏钱 '+fmt(r.pain,0))+(r.heat!=null?'<span class="diagnosis">'+diagnostic(r)+'</span>':'')+'</button>'}).join('')
}
function allThemes(){
 let group=['主线','异动','活跃热点','前期热点','观察'],top=keys.filter(k=>now(k).category!=='观察'||view)
 const rank=k=>1000*group.indexOf(now(k).category)-(now(k).tag==='龙头补跌'?200:0)-Math.abs(now(k).ret)*10-now(k).heat
 let seq=top.sort((a,b)=>rank(a)-rank(b))
 return section('板块周期与关键变化','<div class="strip"><div class="headStrip"><span>主题</span><span class="laneAxis"><span>'+short(Math.max(0,day-14))+'</span><span>近 15 个交易日</span><span>'+short(day)+'</span></span><span>阶段</span><span class="what">节点或特征</span><span class="end">当日均值</span></div>'+seq.map(k=>{
 let r=now(k),a=B.cycle[k].slice(Math.max(0,day-14),day+1)
 return '<button onclick="jump(keys['+keys.indexOf(k)+'],day)"><b>'+k+'</b><span class="lane">'+a.map(x=>'<span style="flex:1;'+tone(x.phase)+'" title="'+x.day+' '+x.phase+' '+pct(x.ret)+'">'+x.phase[0]+'</span>').join('')+'</span>'+flag(r.phase+' · '+r.streak+'日',r.phase)+'<span class="what">'+(r.node||r.tag)+'</span><span class="end">'+paint(r.ret)+'</span></button>'}).join('')+'</div>'+note('固定观察组等权均值。节点只在状态切换幅度较大或发生关键事件时标出。'),buttons([[0,'热点与异动'],[1,'全部 20 组']],view,'setView'))
}
function setView(v){view=v;render()}
function categories(){
 return '<div class="summaries">'+['主线','异动','活跃热点','前期热点'].map((cat,i)=>{
 let a=keys.filter(k=>now(k).category===cat).sort((x,y)=>i===3?now(x).ret-now(y).ret:now(y).ret-now(x).ret)
 return '<div><div class="row">'+flag(cat)+'<small>'+a.length+' 组</small></div>'+(a.length?a.slice(0,3).map(k=>{let r=now(k);return '<div class="mini"><div class="row">'+link(k)+paint(r.ret)+'</div><small>'+r.nup+'/'+r.n+' 上涨 · '+(r.bestR>=8&&r.breadth<50?'个股独强':r.tag)+'</small></div>'}).join('')+(a.length>3?'<details class="otherGroups"><summary>其余 '+(a.length-3)+' 组</summary>'+a.slice(3).map(k=>'<div class="row">'+link(k)+paint(now(k).ret)+'</div>').join('')+'</details>':''):note('当日尚无符合条件的观察组。'))+'</div>'}).join('')+'</div>'
}
function aiBlock(){
 let a=B.ai
 if(!live())return ''
 if(!a)return note('本次数据未匹配到新的模型解读，当前只展示规则结果。')
 let entries=Object.entries(a.analysis).slice(1)
 const corrected=isDec15()&&a.generated==='2026-12-15 15:08'
 if(corrected)entries=entries.map(([k,v])=>k==='主线'?[k+' · 行情复核','机器人组 10 只中 9 只上涨，5 只封板。三花智控、拓普集团收涨，华东重机跌停拉低中军均值。原解读把中军平均下跌误述为全部下跌。']:[k,v])
 return section('GPT 盘面研判','<div class="matrix">'+entries.map(([k,v])=>sentence(esc(k),esc(v))).join('')+'</div>'+note('解读仅依据公开行情摘要，未纳入公告、消息、委托队列或成交账户。'+(corrected?'主线段经行情复核改写，总判断将溢价对象限定为昨日涨停组。公告研究与八时点走势另行计算。':'')+(a.reviewed?'已依据快照核对并修订'+a.reviewed.join('、')+'。':'')+''),small('中转站返回 '+esc(a.model)+(a.reviewed?' · 已校订':'')+' · 生成于 '+esc(a.generated)))
}
function compareMood(){
 let a=wide(),m=M[day],b=B.noon
 return '<div class="brief">'+sentence('情绪　'+trend('cycle'),(live()&&b?'午间'+b.market.phase+'，当前'+m.phase+'。':'当前'+m.phase+'。')+'上涨 '+num(a.up)+' 家，下跌 '+num(a.dn)+' 家。'+(live()&&b?'较午间上涨家数变化 '+sig(a.up-b.wide.up,0)+'。':''))+sentence('赚钱效应　'+trend('gain'),'昨强续涨 '+rto(a.more,a.strong)+'，平均 '+paint(a.earn)+'，开盘至今 '+paint(a.follow)+'。')+sentence('亏钱效应　'+trend('pain'),'昨强反跌 ≥5% 的有 '+shownCount(a.reverse)+' 只。昨弱续跌 '+rto(a.sink,a.weak)+'，其中 '+shownCount(a.sink5)+' 只再跌 ≥5%。')+'</div>'+(live()&&a.detailMissing?.length?note('本日收盘归档未包含 '+a.detailMissing.length+' 项个股细分统计，相关位置显示为“—”。'):'' )
}
function evidence(){
 if(!live())return ''
 let a=G.昨日涨停,b=G.昨日二板,s=G.昨日首板,c=G.昨日跌停,highest=P.length?Math.max(...P.map(x=>x.h)):null,top=highest==null?'':P.filter(x=>x.h===highest).map(x=>x.name).join('、')
 let old=P.filter(x=>x.y===Math.max(...P.map(v=>v.y))).map(x=>esc(x.name)+' '+x.y+' 板，当前'+explain(x)).join('、')
 let z=P.filter(x=>x.y===2&&x.h),p=keys.filter(k=>now(k).ret>=1.5&&now(k).breadth>=70&&now(k).cap>=0)
 let separate=keys.filter(k=>now(k).bestR>=8&&now(k).breadth<50)
 let fail=P.filter(v=>v.y>=2&&!v.h&&v.r<=-5).map(v=>esc(v.name))
 return section('超短线信号与验证条件','<div class="matrix">'+
 sentence('高度变化',board.partial?'收盘摘要记录的高位样本 '+(old||'缺失')+'。完整梯队名单未保留，无法核实全市场最高板及次高梯队。':old+'。当前最高为 '+esc(top)+' '+shownCount(highest)+' 板。'+(P.some(v=>v.h===highest-1)?'次高梯队仍有承接。':'下一梯队空缺，留意最高板开板时是否出现跟跌。'))+
 sentence('中位股风险','昨二板晋级 '+shownCount(b.sealed)+'/'+shownCount(b.n)+'，开盘至今均值 '+paint(b.intra)+'。'+(z.length?'晋级的 '+z.map(x=>esc(x.name)+(x.flat?' 为一字板':'')).join('、')+'。':'')+'昨首板开盘后均值 '+paint(s.intra)+'。')+
 sentence('接力盈亏','昨板对昨收 '+paint(a.premium)+'，从开盘算 '+paint(a.intra)+'。'+(a.premium>0&&a.intra<0?'隔夜持有仍有平均溢价，开盘接力却出现亏损。':'两种入场时点的收益要分开观察。'))+
 sentence('负反馈延续','昨日跌停的 '+shownCount(c.n)+' 只中 '+shownCount(c.down)+' 只仍跌停。昨日连板断板且跌幅达 5% 的有 '+fail.length+' 只，包括 '+(fail.slice(0,5).join('、')||'暂无')+'。')+
 sentence('有无扩散','上涨面达七成、均涨至少 1.5% 且中军不跌的有 '+(p.map(k=>link(k)).join('')||'暂无')+'。'+(separate.length?separate.join('、')+' 出现强股涨至少 8% 但组内不足半数上涨。':''))+
 sentence('下一步看什么','若昨日涨停股开盘后均值转正、跌停家数从 '+shownCount(G.今日跌停.n)+' 家收缩，修复可信度提高。若高标掉队且中位断板继续大跌，退潮风险上升。')+'</div>',go(7,'对应名单'))
}
function home(){
 let a=wide(),m=M[day],z=B.handoffs.filter(z=>z.i===day),leaders=keys.filter(k=>now(k).category==='主线').sort((a,b)=>now(b).ret-now(a).ret)
 let ai=live()?B.ai?.analysis:null
 let headline=(m.node||m.phase)+'　'+(leaders.length?leaders.slice(0,2).join('、')+'居前':'主线尚未形成共振')
 let title=live()&&B.noon?'前收 → 午间 → 当前':'前收 → 所选日'
 $('main').innerHTML=head(headline,dates[day]+' · '+at()+'　'+title+'　分数按沪深长样本计算，家数取'+(B.recent[dates[day]]?'沪深京':'沪深')+' '+num(a.n)+' 只可比股')+
 (ai?'<div class="summaryBand"><b>'+esc(B.ai.model)+(isDec15()?' 研判 · 已复核　':' 研判　')+'</b>'+esc(isDec15()&&B.ai.generated==='2026-12-15 15:08'?ai.总判断.replace('昨日强势股相对昨收尚有溢价','昨日涨停组相对昨收尚有溢价').replace('；','。'):ai.总判断)+'</div>':'')+
 compareMood()+(live()?'<div class="summaryBand"><a href="龙虎榜.html" style="font-weight:700;color:#155949">龙虎榜 · 热点股与席位动向 ↗</a>　按独立披露日更新，可查近十日机构、游资关联及跨股买卖。'+['000158','002685','002281'].map(c=>'<a style="color:#155949;margin-right:12px" href="龙虎榜.html?code='+c+'">'+esc(name(c))+'</a>').join('')+'</div>':'')+categories()+tapeHome()+
 '<div class="intro"><div><div class="row"><h2>情绪与盈亏效应</h2>'+span()+'</div>'+stages(M)+'<div class="flowchart" id="curve"></div>'+go(5,'盈亏传导')+go(6,'同类日后续')+'</div><div><div class="row"><h2>关键节点</h2>'+(live()?go(7):go(1))+'</div>'+
 (live()?'<article class="event"><h3>接力分层 · '+shownCount(G.今日首板.n)+' 只首板，'+shownCount(G.今日涨停.n!=null&&G.今日首板.n!=null?G.今日涨停.n-G.今日首板.n:null)+' 只连板</h3><p>昨日首板晋级 '+shownCount(G.昨日首板.sealed)+'/'+shownCount(G.昨日首板.n)+'，二进三 '+shownCount(G.昨日二板.sealed)+'/'+shownCount(G.昨日二板.n)+'。昨日涨停股均涨跌 '+paint(G.昨日涨停.premium)+'，开盘后 '+paint(G.昨日涨停.intra)+'。</p></article>':'')+
 z.slice(0,2).map(z=>handoff(z)).join('')+keys.filter(k=>now(k).node&&!z.some(t=>t.theme===k)).sort((a,b)=>Math.abs(now(b).ret)-Math.abs(now(a).ret)).slice(0,z.length?1:3).map(k=>'<article class="event"><h3>'+link(k)+flag(now(k).node,now(k).phase)+'</h3><p>'+diagnostic(now(k))+'</p></article>').join('')+
 (live()?go(3,'急跌与候选股分时'):'')+'</div></div>'+
 '<div class="idx">'+D[day][10].map(([v,r],i)=>'<span>'+B.idx[i]+' '+fmt(v,2)+' '+paint(r)+'</span>').join('')+'</div>'+
 breakFocus()+evidence()+decEvidence()+aiBlock()+allThemes()+externalBoards()+calendar()
 if(window.echarts){emotion();drawTape()}
 if($('cal'))$('cal').scrollLeft=$('cal').scrollWidth
}
function externalBoards(){
 if(!live())return ''
 let e=B.extra
 function side(title,list){return '<div><h3>'+title+'</h3>'+table(['方向','涨跌','涨 / 跌','领涨'],list.map(a=>[a[0],paint(a[1]),a[2]+' / '+a[3],esc(a[4])]))+'</div>'}
 let concepts=e.concepts.filter(r=>/机器人执行器|人形机器人|减速器|半导体概念|华为昇腾|华为鲲鹏|算力租赁|新零售/.test(r[0]))
 let names=new Set(),ind=e.industries.filter(r=>{let base=r[0].replace(/[ⅡⅢ]/g,'');if(names.has(base)||r[2]+r[3]<15)return false;names.add(base);return true})
 if(!concepts.length&&!ind.length)return note('本次东财行业和概念榜缺失，板块结论仅限固定观察组。')
 return section('观察组外的强弱对照','<div class="compare">'+side('相关概念',concepts)+side('行业选例 · 至少 15 家涨跌',ind.slice(0,8))+'</div>'+note('独立榜单口径，取有数据的概念和行业。成分可能交叉，无法直接加总。'),small('东方财富 · '+(concepts[0]?.[5]||ind[0]?.[5])))
}
