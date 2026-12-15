// Matched observations and historical cohorts use fixed, explicitly dated research cuts.
const labData=B.lab,robustData=B.robust,microData=B.micro,catalystData=B.catalyst
let researchMode=0,studyYear='2026',studyBoard=0,strategy='三板及以上',friction=20,studyPair='二板和首板',strictMatch=1,caseKey='当日浮盈变隔夜亏损',condition='情绪冰点',microGroup='回封',catalystYear='2026',catalystCase='robot_training_2026'
const studyPeriods=['2025','2026','上半年','下半年','近60日','两年']
const studyModes=['接力实证','同日配对','情绪与收益','成败复盘','封板与竞价','短线观察框架','利好兑现']
const rate1=v=>v==null?'—':fmt(v,1)+'%'
const rangeText=x=>x?.[0]!=null?'['+sig(x[0])+', '+sig(x[1])+']':'样本不足'
const groupLabels=['全部涨停','首板','二板','三板及以上','市场最高板','一字涨停','非一字涨停','昨日触板未封','连板中断','断板大跌','断一日再板','容量趋势','大额涨停','非大额涨停','跌停','高点回撤八点','首板缩量','首板常量','首板放量','低量连板','增量连板','昨板低开','昨板开零至三','昨板开三至七','昨板开七以上']
const groupName=k=>({'昨日触板未封':'触板未封','高点回撤八点':'高点回撤 ≥8%','昨板低开':'次日低开','昨板开零至三':'次日高开 0 至 3%','昨板开三至七':'次日高开 3 至 7%','昨板开七以上':'次日高开 ≥7%','低量连板':'缩量连板','增量连板':'放量连板','大额涨停':'成交前百涨停','非大额涨停':'其余涨停'}[k]||k)
const labelYear=y=>({'上半年':'2026 上半年','下半年':'2026 下半年','近60日':'末 60 日','两年':'两年合并'}[y]||y)
function selector(label,arr,current,fn,display=x=>x){
 return '<label class="selectLabel">'+esc(label)+'<select aria-label="'+esc(label)+'" onchange="'+fn+'(this.value)">'+arr.map(k=>'<option value="'+esc(k)+'" '+(k===current?'selected':'')+'>'+esc(display(k))+'</option>').join('')+'</select></label>'
}
function labGo(x){researchMode=x;move(8)}
function setStudyYear(x){studyYear=x;render()}
function setStrategy(x){strategy=x;render()}
function setBoard(x){studyBoard=x;render()}
function setFriction(x){friction=x;render()}
function setPair(x){studyPair=x;render()}
function setStrict(x){strictMatch=x;render()}
function setCase(x){caseKey=x;render()}
function setCondition(x){condition=x;render()}
function setMicroGroup(x){microGroup=x;render()}
function setCatalystYear(x){catalystYear=x;render()}
function setCatalystCase(x){catalystCase=x;render();$('policyHead')?.scrollIntoView({block:'start'})}
const groupAt=(k=strategy,y=studyYear)=>labData.table[y][studyBoard][k]
function research(){
 const p=labData.periods[studyYear],short=researchMode===2
 if(short&&!['2025','2026','两年'].includes(studyYear))studyYear='2026'
 const period=labData.periods[studyYear]
 let controls=[3,5,6].includes(researchMode)?'':selector('信号期',short?['2025','2026','两年']:studyPeriods,studyYear,'setStudyYear',labelYear)
 if(researchMode===0)controls+=selector('收盘分组',groupLabels,strategy,'setStrategy',groupName)+buttons([[0,'沪深'],[10,'10%'],[20,'20%']],studyBoard,'setBoard')+selector('往返摩擦',[0,20,50],friction,'setFriction',x=>x+' bp')
 if(researchMode===1)controls+=selector('匹配对象',Object.keys(robustData.results[studyYear].pairs),studyPair,'setPair')+buttons([[0,'基础匹配'],[1,'再匹配成交额']],strictMatch,'setStrict')
 if(researchMode===2)controls+=selector('收盘环境',Object.keys(robustData.results[studyYear].market),condition,'setCondition')
 if(researchMode===3)controls+=selector('案例类型',Object.keys(robustData.cases),caseKey,'setCase')
 if(researchMode===4)controls+=selector('结构分组',['梯队','首封时间','回封','封单','竞价','换手','题材'],microGroup,'setMicroGroup')
 if(researchMode===6)controls=selector('研究年份',['2025','2026'],catalystYear,'setCatalystYear')+selector('事件案例',catalystData.cases.map(x=>x.id),catalystCase,'setCatalystCase',x=>catalystData.cases.find(c=>c.id===x)?.title||x)
 const spanText=researchMode===6?'2025-01-02 至 2026-11-20':researchMode===5?'按交易时段组织的观察清单':researchMode===3?'2025-01-02 至 2026-11-12':period[0]+' 至 '+period[1]
 $('main').innerHTML=head(studyModes[researchMode],spanText+(researchMode===6?' · 业绩预告对齐下一次竞价，分开观察日内表现与 T+1 退出':researchMode===5?' · 盘面验证流程':' · 历史信号按收盘确定，结果留出后续交易日'),false)+
 '<div class="labnav">'+buttons(studyModes.map((k,i)=>[i,k]),researchMode,'labGo')+'</div><div class="labctl">'+controls+'</div><div id="labBody"></div>'
 ;[studyResults,pairPage,marketPage,casePage,microPage,checklistPage,catalystPage][researchMode]()
}
function sampleBar(n,m,c){
 return '<div class="bar slim"><i style="width:'+(m?Math.min(100,100*n/m):0)+'%;background:'+c+'"></i></div>'
}
function pushMetric(label,number,desc){
 return '<div><small>'+label+'</small><h2>'+number+'</h2><p>'+desc+'</p></div>'
}
function studyResults(){
 const z=groupAt(),fee=friction/100,smallN=z.sale<40||z.nd<20,flagOpen=strategy.startsWith('昨板')
 const cohorts=groupLabels.filter(k=>!k.startsWith('昨板')||flagOpen)
 let html='<div class="readout">'+pushMetric('次日可观察',num(z.seen)+' / '+num(z.n),'剔除失联、未成交或状态不符的记录')+pushMetric('开盘不在限价',num(z.ok),'涨停开 '+num(z.openCap)+' · 跌停开 '+num(z.openFloor))+pushMetric('退出窗口内有结果',num(z.sale),z.delayed+' 笔推迟，另有 '+z.missing+' 笔未完成')+pushMetric('亏损至少 5%',rate1(z.loss),z.N5+' 笔 · 其中 '+z.N10+' 笔亏损至少 10%')+'</div>'
 if(!z.sale){$('labBody').innerHTML=html+note('该筛选下没有完整退出样本。');return}
 let path='<div class="walk">'+[
 ['信号收盘','观察 '+num(z.n)+' 次','按当日已知信息归类'],
 ['次日开盘',paint(z.sameGap),'相对前收的平均开幅'],
 ['当日收盘',paint(z.sameIntra),'从开盘算的浮动收益'],
 ['最早退出开盘',paint(z.gross),'从参与开盘算，未扣费用']
 ].map(x=>pushMetric(...x)).join('')+'</div>'
 html+='<div class="call"><b>'+groupName(strategy)+'　</b>'+(smallN?'有效样本较少，避免据此排序。':'')+(flagOpen?'该分组使用次日开盘后才知道的信息，仅用于复盘。':'')+
 '同一批 '+num(z.sale)+' 次，开盘参与至收盘平均 '+paint(z.sameIntra)+'，至退出基准变为 '+paint(z.gross)+'。中位数 '+paint(z.p50)+'，最差一成的分界为 '+paint(z.p10)+'。</div>'+
 section('同一批股票，四个时点',path+note('开幅属于原持有人。浮动收益与退出收益均从次日开盘计算，不能相加。若随后开盘跌停或无有效报价，顺延至第一个可用开盘，最长观察五个卖出日。开盘价是研究基准，实际成交没有保证。'))+
 '<div class="compare"><div>'+section('实际参与门槛',table(['观察口径','分母','再次封板','比例'],[['所有有效报价',z.seen,z.nextBoard,rate1(z.cont)],['开盘不在限价',z.ok,z.adv,rate1(z.accessible)]])+
 '<div class="ruler"><span>推迟退出</span>'+sampleBar(z.delayed,z.sale,'#166c5b')+'<b>'+rto(z.delayed,z.sale)+'</b></div>'+note('只保留正常退出者，毛均值为 '+pct(z.fixedExit)+'。将未完结样本按亏损 30% 计的压力情景为 '+pct(z.markLow)+'。后者不代表最坏情况。'))+'</div>'+
 '<div>'+section('成本与市场对照',table(['口径','估计值'],[['扣 '+friction+' bp 后的逐笔均值',paint(z.gross-fee)],['先按日等权的毛均值',paint(z.dayAvg)],['对同日同板别基准的日均超额',paint(z.excess)],['日等权均值的 95% 区间',rangeText(z.range)]])+note('区间按五个交易日成块重抽，仅在年度样本且样本充分时计算。1 bp = 0.01 个百分点。'))+'</div></div>'+
 section('跨期稳定性',table(['信号期','有效笔数','均值','中位数','日等权','亏损 ≥5%','推迟退出'],studyPeriods.map(y=>{let s=groupAt(strategy,y);return [labelYear(y),s.sale,paint(s.gross),paint(s.p50),paint(s.dayAvg),rate1(s.loss),s.delayed]}))+
 note('整年与子区间有重叠。2026 年最后一个信号日为 11 月 12 日。近 60 日指这个截止点以前的 60 个信号交易日。'))+
 section('各组接力的盈亏与尾部风险',table(['收盘时已知的分组','有效笔数','开盘后当日','退出毛均值','毛收益中位','亏损 ≥5%','亏损 ≥10%','推迟退出'],cohorts.map(k=>{
 let a=groupAt(k);return ['<button onclick="chooseGroup('+groupLabels.indexOf(k)+')">'+groupName(k)+'</button>',a.sale,paint(a.sameIntra),paint(a.gross),paint(a.p50),rate1(a.loss),rate1(a.dd),a.delayed]}))+
 note('分组存在交叉，不可相加。首板缩量、常量、放量分别为成交额比过去 20 日中位数小于 1、1 至不足 2、至少 2。连板比较过去 5 日均额。容量趋势要求成交额前 100，五日涨幅 ≥8%，当日上涨且未涨停。高点回撤按收盘相对最高价计算。'))+
 (flagOpen?note('次日开幅分组是事后条件统计，不允许用最终开盘价反推当时一定可参与。'):'')+labNote()
 $('labBody').innerHTML=html
}
function chooseGroup(i){strategy=groupLabels[i];move(8)}
function pairPage(){
 const z=robustData.results[studyYear].pairs[studyPair][strictMatch],isGap=studyPair.startsWith('大'),labels=isGap?['高开 ≥7%','高开 0 至不足 3%']:[studyPair.startsWith('高')?'三板及以上':'二板','首板']
 let names=[['hit','再次封板率'],['large','退出亏损 ≥5%'],['wins','退出盈利占比'],['intr','开盘至收盘均值'],['gross','开盘至退出均值']]
 const sentenceRisk=z.large.interval[0]>0?'大亏比例更高，区间未跨零。':'大亏差异的不确定性仍高。'
 $('labBody').innerHTML='<div class="call"><b>'+labels[0]+' 相对 '+labels[1]+'</b>　再次封板率相差 '+sig(z.hit.delta)+' 个百分点，大亏率相差 '+sig(z.large.delta)+' 个百分点。'+sentenceRisk+(z.gross.interval[0]<=0&&z.gross.interval[1]>=0?'平均收益差的区间包含零。':'')+'</div>'+
 '<div class="readout">'+pushMetric('可用于比较的日期',z.n+' 日','匹配组 '+z.cells+' 个')+pushMetric('匹配覆盖率',rto(z.matched,z.test),z.matched+' / '+z.test+' 笔目标样本')+pushMetric('大亏差距',sig(z.large.delta)+' 点','95% 区间 '+rangeText(z.large.interval))+pushMetric('收益差距',sig(z.gross.delta)+' 点','95% 区间 '+rangeText(z.gross.interval))+'</div>'+
 section('同日配对结果',table(['比较项',...labels,'前组减后组 / 点','95% 区间 / 点'],names.map(([k,label])=>[label,rate1(z[k].first),rate1(z[k].other),sig(z[k].delta),rangeText(z[k].interval)]))+
 note('组内取平均，再对同日配对组等权，最后对不同日期等权。基础配对要求同交易日、同 10% 或 20% 限幅，'+(isGap?'同为首板、二板或三板以上。开盘强度属于事后分组。':'开盘涨幅位于相同区间，分界为 −3%、0%、3%、7%。')+(strictMatch?'额外匹配信号日成交额，按 3、10、30 亿元分档。':'')+'样本只保留有退出结果的记录。'))+
 section('周期改变后是否仍成立',table(['信号期','共同日','封板差 / 点','大亏差 / 点','大亏差区间','收益差 / 点','收益差区间'],studyPeriods.map(y=>{let t=robustData.results[y].pairs[studyPair][strictMatch];return [labelYear(y),t.n,sig(t.hit.delta),sig(t.large.delta),rangeText(t.large.interval),sig(t.gross.delta),rangeText(t.gross.interval)]})))+labNote()
}
const envLabels={'情绪冰点':'情绪判为冰点','情绪退潮':'情绪判为退潮','情绪分歧':'情绪判为分歧','高位大亏集中':'昨连板至少五只，今日跌幅达 5% 的占比 ≥35%','弱股连续跌停':'昨日跌停至少五只，今日继续跌停占比 ≥40%','高标断层':'昨日市场高度 ≥4 板且所有最高板均未晋级','封板稳定':'触及涨停股中收盘封住的占比 ≥80%','高位弱低位强':'昨日连板不少于五只，非限价开盘的昨连板开盘后均跌，昨首板均涨','指数红接力亏':'上证收红，非限价开盘的昨板股从开盘到收盘平均亏损'}
function marketPage(){
 const rows=robustData.results[studyYear].market,a=rows[condition],s=labData.market[studyYear][condition]
 $('labBody').innerHTML='<p class="call">'+envLabels[condition]+'。在 '+a.n+' 个信号日中，次日情绪分上升 '+a.moodUp+' 次，其中 '+a.disagreement+' 次按开盘基准接力到退出仍未赚钱。</p>'+
 '<div class="readout">'+pushMetric('次日情绪回升',rto(a.moodUp,a.n),a.moodUp+' 个交易日')+pushMetric('次日过半个股上涨',rto(a.broadUp,a.n),a.broadUp+' 个交易日')+pushMetric('接力组合最终盈利',rto(a.moneyUp,a.n),a.moneyUp+' 个交易日')+pushMetric('情绪与接力同时改善',rto(a.both,a.n),a.both+' 个交易日')+'</div>'+
 section('不同收盘信号后的次日表现',table(['当日环境','天数','情绪上升','接力盈利','情绪升但接力不赚','开盘至收盘','开盘至退出','95% 区间'],Object.entries(rows).map(([k,r],i)=>['<button onclick="setCondition(Object.keys(envLabels)['+i+'])">'+k+'</button>',r.n,rto(r.moodUp,r.n),rto(r.moneyUp,r.n),r.disagreement,paint(r.mean.intra),paint(r.mean.gross),rangeText(r.interval)]))+
 note('接力组合为信号日所有符合条件的涨停股，按日等权汇总，不含费用。极低分后可能自然回升。情绪回升的比例不能当作盈利率。'))+
 section('信号出现的日期', '<div class="sectorLine">'+s.list.map(x=>'<button onclick="day='+dates.indexOf(x)+';move(0)">'+x+'</button>').join('')+'</div>')+labNote()
}
function casePage(){
 let a=robustData.cases[caseKey]
 $('labBody').innerHTML='<p class="summaryBand">同一天也可能出现完全相反的结果。下列样本按结果分类，每年从最近日期起选取，每天只保留成交额最高的一只。案例用于理解过程，不用于估算概率。</p>'+
 section(caseKey,table(['信号日','个股','原板数','接力日','开盘价','开盘后浮盈亏','次日开盘受限','退出日','毛收益'],a.map(x=>['<button onclick="day='+dates.indexOf(x.day)+';move(0)">'+x.day+'</button>',esc(x.name)+' '+x.code,x.height||'断板',x.entryDay,fmt(x.entryOpen/100,2),paint(x.intr),x.blocked?'跌停':x.delay?'无有效报价':'否',x.exitDay,paint(x.gross)])))+
 section('同日两条结局 · 2026 年 11 月 12 日','<div class="compare">'+['当日浮盈变隔夜亏损','高位成功晋级'].map(k=>{let x=robustData.cases[k].find(x=>x.entryDay==='2026-11-12');return x?sentence(esc(x.name)+' · '+x.height+' 进 '+(x.height+1),'开盘 '+fmt(x.entryOpen/100,2)+' 元，收盘 '+fmt(x.entryClose/100,2)+' 元，浮盈 '+paint(x.intr)+'。至次日开盘 '+paint(x.gross)+'。'):''}).join('')+'</div>')+labNote()
}
function microChart(id,labels,series,unit='',group=false){
 const el=$(id);if(!el||!labels.length)return
 const chart=echarts.init(el,null,{renderer:'canvas'});charts.push(chart)
 chart.setOption({animation:false,color:['#b63832','#167565','#c18022'],textStyle:{fontFamily:'Arial,PingFang SC,Microsoft Yahei,sans-serif',color:'#52656a'},grid:{top:36,left:48,right:18,bottom:group?66:48},legend:{show:group,left:0,top:4,textStyle:{fontSize:11}},tooltip:{trigger:'axis',confine:true,backgroundColor:'#fff'},xAxis:{type:'category',data:labels,axisLabel:{fontSize:10,interval:0,rotate:labels.length>4?20:0,hideOverlap:true},axisTick:{show:false},axisLine:{lineStyle:{color:'#c6d4cf'}}},yAxis:{type:'value',scale:false,axisLabel:{fontSize:10,formatter:'{value}'+unit},splitLine:{lineStyle:{color:'#e0e7e4'}}},series:series.map(s=>({name:s.name,type:'bar',data:s.data.map(v=>v==null?null:{value:+v,itemStyle:{color:s.colors?(v>=0?'#af3426':'#08745f'):undefined}}),barMaxWidth:30,label:{show:!group,position:'top',fontSize:10,formatter:p=>p.value==null?'':fmt(p.value,1)+unit},markLine:s.zero?{silent:true,symbol:'none',data:[{yAxis:0}],lineStyle:{color:'#77898b',type:'dashed'}}:undefined}))})
}
const microPairs=[['回封','早封有回封','早封无间隔'],['封单','封单比高','封单比低'],['竞价','竞价比至少10%','竞价比不足2%'],['首封时间','早盘首封','尾盘首封'],['换手','自由换手高','自由换手低'],['题材','同题至少五只','同题至多两只']]
function microPage(){
 const y=studyYear,z=microData.byYear[y],panel=z.panels[microGroup],stats=panel.stats
 const items=Object.entries(stats),check=microData.check
 const quality='<div class="readout">'+pushMetric('重叠涨停事件',num(check.seen),'两个数据版本都可匹配')+pushMetric('退出价完全复核',num(check.same)+' / '+num(check.complete),'同代码、同日的完整结果')+pushMetric('独立样本证券',num(check.stocks),'2025–2026 年 · 截止 2026-11-20')+pushMetric('有效观察日',num(check.days),'历史开盘、封板和竞价字段分开核验')+'</div>'
 const cohortTable=table(['信号分组','样本数','有效退出','日数','次日开幅','退出毛均值','亏损 ≥5%','再次封板'],items.map(([k,v])=>[esc(k),num(v.n),num(v.closed),num(v.days),paint(v.gap),paint(v.gross),rate1(v.risk),rate1(v.again)]))
 const sampleRows=microPairs.map(([k,a,b])=>{let x=z.panels[k].contrast[2];return [k,a+' − '+b,x.n?x.n+'日':'配对不足',x.matched?num(x.matched)+' / '+num(x.target):'—',paint(x.mean.gross),rangeText(x.ci.gross),paint(x.mean.risk),rangeText(x.ci.risk)]})
 const t=microData.touches[y],tg=['集合竞价/开盘','09:30–10:00','10:00–11:30','13:00–14:30','14:30–收盘'],tv=tg.map(k=>t[k]?.sealRate??null)
 $('labBody').innerHTML=quality+
 '<div class="microgrid"><section><h2>'+esc(microGroup)+' · 假设开盘参与后的结果</h2>'+cohortTable+'<div id="microGross" class="microchart"></div><small>退出收益从 T+1 开盘算到最早通常可卖的 T+2 开盘，按完整退出样本计算，未扣成本。</small></section><section><h2>不同盘口特征的严格同日配对</h2><p class="call">左组减右组。先匹配同日、涨跌幅制度和连板高度，再匹配次日开幅、信号日成交额档、自由流通换手档。开幅在集合竞价后才知道，只用来拆解价格影响。</p><div id="microDiff" class="microchart"></div>'+table(['检验','比较','配对日期','目标组覆盖','退出毛均值差','95%区间','大亏率差','95%区间'],sampleRows)+'</section></div>'+
 section('首次触及涨停后最终封住的比例','<div class="microchart" id="microSeal"></div>'+table(['首次触及时段','触板样本','日终封住','封住比例','其中最终退出样本'],tg.map(k=>{let a=t[k]||{};return [k,num(a.touches||0),num(a.sealed||0),rate1(a.sealRate),num(a.exit||0)]}))+
 note('越接近收盘才首次触板，留给价格再次打开的时间越短。因此尾盘组较高的收盘封住比例是时间暴露差异，不能直接当成封板质量。竞价或开盘触板单独列出。'))+
 '<div class="compare"><div>'+section('怎么读这些差异',note('首封时刻单独分组，严格匹配后的收益差区间在两年都覆盖零。竞价金额占前一交易日成交额达到 10% 的股票原始大亏比例更高，控制次日开幅、金额和换手后，收益差区间仍覆盖零，配对样本更少。强竞价可能主要体现为更贵的开盘价。')+note('早盘封板后至少一次回落、随后再次触板封住，2026 年的配对收益差仍为正。2025 年在最严格匹配后区间包含零，证据尚未跨年稳定。首次与末次封板时间只说明发生过再次封板，不包含开板持续时间、队列大小变化或席位身份。'))+'</div><div>'+section('历史交接信号的命中率',handoffEvidence())+'</div></div>'+microNote()
 microChart('microGross',items.map(([k])=>k),[{name:'T+2 开盘毛均值',data:items.map(([,v])=>v.gross),zero:true}],'%',false)
 const pairs=microPairs.map(([k,a,b])=>{let x=z.panels[k].contrast[2];return [k,x.n?x.mean.gross:null]})
 microChart('microDiff',pairs.map(x=>x[0]),[{name:'退出毛收益差',data:pairs.map(x=>x[1]),zero:true,colors:true}],'点',false)
 const tt25=microData.touches['2025'],tt26=microData.touches['2026'];
 microChart('microSeal',tg,[{name:'2025 封住比例',data:tg.map(k=>tt25[k]?.sealRate??null)},{name:'2026 封住比例',data:tg.map(k=>tt26[k]?.sealRate??null)}],'%',true)
}
const resolvedHandoffs=y=>B.handoffs.filter(z=>B.days[z.i][0].startsWith(y)&&z.counted&&z.outcome?.judge&&z.new)
function handoffEvidence(){
 const rows=['2025','2026'].map(y=>{const q=resolvedHandoffs(y);const c=Object.fromEntries(['确认接替','卡位失败','仅逆势独立'].map(k=>[k,q.filter(z=>z.outcome.judge===k).length]));return [y,q.length,c['确认接替'],c['卡位失败'],c['仅逆势独立'],rate1(q.length?100*c['确认接替']/q.length:null)]})
 return table(['年份','独立信号','两日确认','失败','仅个股独立','确认率'],rows)+note('固定 20 个自选主题、去除三日内重复信号。确认要求候选、原龙头和板块在随后两日共同满足条件。候选强于原核心只表示相对强度，不证明资金切换。')
}
function microNote(){
 return '<details><summary>历史数据、字段和计算边界</summary><p class="copy">第二套公开逐日筛选表覆盖 2025 年 1 月 2 日至 2026 年 11 月 20 日。原始表共约 '+num(microData.health['2026'].raw+microData.health['2025'].raw)+' 条普通沪深股票日期。涨跌停参考价按该日数据校验，排除 ST、风险标记、交易状态异常和价格制度不符样本。两个来源总计 '+num(microData.check.seen)+' 个相同涨停事件，其中 '+num(microData.check.complete)+' 个完整退出结果逐一相等。样本池不同，未将两边样本拼接。</p><p class="copy">首次封板和末次封板取自数据商日表。封单金额除以前一日成交额。竞价成交额除以前一日成交额，只有开盘参考价与开盘价及竞价额量关系核验通过才使用。题材取首标签，且题材分组只数的是同标签涨停股，不代表全板块上涨面。资讯标签可能事后回填。</p><p class="copy">假设收盘信号 D 后，D+1 开盘不在涨跌停价时以开盘作参与基准，D+2 才可按 T+1 规则卖出。遇跌停开盘最多顺延五个交易日。开盘价不保证实际成交，跌停开盘也不代表一定无法卖出。毛收益未扣佣金、印花税、冲击成本。区间按五日连续日块抽样。分组多、相互依赖和观察池选择带来偏差，不能把配对相关解释成因果。</p></details>'
}
function checklistPage(){
 const phases=[['集合竞价 · 09:15–09:25','对比最终竞价价、竞价成交额 / 前日成交额、未匹配量和全市场方向。分清可撤单阶段与不可撤单阶段。高开幅度和竞价金额一起读。只看红绿或未匹配量容易把价格发现误当成新增需求。'],['开盘 · 09:30–10:00','先看昨日涨停、昨日连板、昨日跌停三组的开盘后收益。记录首板、二板、市场最高板晋级与跌停打开数量。首封、炸板、回封各自计数，区分一字板与换手板。'],['上午 · 10:00–11:30','对每条热点同时看龙头、中军、跟涨广度和成交额集中度。观察核心是否强于同组中位数、容量是否同步。指数与涨停股赚钱效应分开看。'],['午后 · 13:00–14:30','检查午间回流能否维持，尤其看中军和低位梯队。前期核心跌停时，把新强股记录为相对强势候选。只有扩散、容量承接和后续持续性同时出现，才升级为卡位。'],['尾盘与收盘','查看炸板回落、回封、跌停封住或撬开、收盘队列和公告风险。记下日终高度及断层。当天新买入受 T+1 约束，隔日退出是盘面设计的一部分。']]
 const ecology=[['涨跌幅与板高分层','主板通常 10%，创业板、科创板通常 20%，风险警示规则在 2026 年 7 月 6 日发生调整。连板高度和价格涨幅不是同一尺度。新股无涨跌幅限制阶段应排除。'],['T+1 与跌停流动性','当天买入股票不能当天卖出。冲高回落后，当日不能用卖出止损假设。次日跌停开盘也要把可成交性单列，不以理论开盘价代替真实卖出。'],['容量与流通盘','用自由流通市值、换手率、成交额分位、封单额 / 前日成交额作规模校正。绝对封单金额大，不等于队列牢固或可成交。'],['题材重叠与存续','概念成分彼此交叉，同一股票能同时属于多个题材。上涨家数、涨停家数、成交额都须注明成分池与时间。题材名单和历史留存偏差要一起披露。'],['消息兑现与风险','把公告原文、业务占比、订单落地、监管风险、减持与解禁时点同价格走势分开核对。概念标签或论坛描述不能替代公司披露。'],['成交信号与身份','分钟级急跌显示的是成交价格变化。公开行情无法识别具体席位、算法阈值或单一资金主体，不能据此给“量化触发”定性。']]
 $('labBody').innerHTML=section('每天按时段做观察',phases.map(([a,b])=>'<article class="checkrow"><b>'+a+'</b><p>'+b+'</p></article>').join(''))+
 section('A 股短线生态里特别容易混淆的事',ecology.map(([a,b])=>'<article class="checkrow"><b>'+a+'</b><p>'+b+'</p></article>').join(''))+
 section('把“情绪”拆成可以核验的几条链',table(['问题','优先证据','容易出现的误判'],[['市场修复了吗？','上涨家数、昨强开盘后表现、跌停延续、涨停质量','指数翻红便认为短线风险解除'],['旧主线退潮了吗？','龙头、中军、同组中位数的先后转弱与次日承接','用一只龙头的分时断言资金或量化集体撤退'],['出现新主线了吗？','同标签涨停扩散、容量股同步、跨日延续与旧核心比较','一个新票逆势强就叫卡位'],['竞价很强吗？','价格、成交额、未匹配量、开盘后收益分层','竞价金额大等于安全或主力看多'],['今天能不能接力？','板高、开幅、T+1退出、尾部概率和流动性','只看晋级率或收盘封板，不看开盘成本和卖出路径']]))+
 section('最近两年“卡位”历史',handoffEvidence()+note('样本来自 20 个人工选定的观察组，存在事后选择偏差，信号阈值是研究设定，不是普适概率。它提示需要跨日验证，也显示候选失败仍常见。'))+
 section('公司公告例子',note('华新精科曾提示机器人用铁芯业务占比较小，不能把概念热度直接当成业绩兑现。浙大网新对智算云业务披露收入变化与持续亏损，价格异动应与公告事实分别核对。具体公告及当前行情时间见报告来源。'))+
 note('页面只用公开行情和公告作研究复盘。这里的清单用于组织观察和验证，不能替代个人判断或交易风控。')
}
function catalystPage(){
 const y=catalystYear,z=catalystData.years[y],m=catalystData.matched[y],ml=catalystData.matched_liquidity[y],rv=catalystData.reversal_proxy[y]
 const bins=catalystData.gap_bins,caseObj=catalystData.cases.find(c=>c.id===catalystCase)||catalystData.cases[0]
 const byYear=['2025','2026'].map(k=>catalystData.years[k])
 const ptext=v=>v==null?'—':paint(v)
 const ciText=v=>v?.[0]!=null?'['+sig(v[0])+'，'+sig(v[1])+']':'样本不足'
 const srows=bins.map(b=>{let q=z[b];return [b,num(q.n),num(q.days),ptext(q.gap_mean),ptext(q.intraday_mean),ptext(q.intraday_median),rate1(q.close_below_preclose),ptext(q.open_buy_next_open_mean),rate1(q.next_open_down_limit)]})
 const matchRows=['2025','2026'].map(k=>{let a=catalystData.matched[k],b=catalystData.matched_liquidity[k];return [k+' 基础匹配',a.days,a.cells,num(a.matched_rows),ptext(a.intraday_delta),ciText(a.intraday_ci),ptext(a.next_open_delta),ciText(a.next_open_ci)]}).concat(['2025','2026'].map(k=>{let b=catalystData.matched_liquidity[k];return [k+' 加流动性匹配',b.days,b.cells,num(b.matched_rows),ptext(b.intraday_delta),ciText(b.intraday_ci),ptext(b.next_open_delta),ciText(b.next_open_ci)]}))
 const sourceLinks=(caseObj.sources||[]).map(k=>{let s=catalystData.sources[k];return s?'<a href="'+esc(s.url)+'" target="_blank" rel="noopener">'+esc(s.title)+'</a>':''}).filter(Boolean).join('　·　')
 const eventRows=caseObj.rows.map(q=>[q.day,q.theme,q.n,ptext(q.open_gap),ptext(q.intraday),ptext(q.close_return),rate1(q.breadth_up),q.cycle_state+' / '+q.market_phase])
 $('labBody').innerHTML=
 forecastIntro()+'<p class="summaryBand">利好兑现要看消息是否新增、价格此前涨了多少、竞价把预期抬到哪里，以及主线和容量股能否承接。下面把全市场高开回落价格代理与可核对的政策案例分开呈现。价格代理没有新闻标签，不能单独证明“利好兑现”。</p>'+
 '<div class="readout">'+pushMetric('有效个股日',num(catalystData.stock_days),'覆盖 '+num(catalystData.stocks)+' 只证券 · '+num(catalystData.trading_days)+' 个交易日')+
 pushMetric('开盘缺口 ≥3%',num(rv.gap_ge3_n),y+' 年有效样本')+
 pushMetric('高开 ≥3% 后收盘低于开盘',rate1(rv.close_below_open_pct),'本年度开盘缺口 ≥3% 样本')+
 pushMetric('高开 ≥3% 后跌回前收',rate1(rv.close_at_or_below_preclose_pct),'按前收口径，更严的回落状态')+'</div>'+
 '<div class="microgrid"><section><h2>'+y+' · 不同开盘缺口的日内回报</h2><div class="microchart" id="catalystGapChart"></div><p class="copy">开盘至收盘均值，单位为百分点。'+(y==='2026'?'2026 样本截至 11 月 20 日。':'2025 全年。')+'对比高开各档的平均表现。开幅反映已付出的价格，不能据此推定消息内容。</p></section><section><h2>高开幅度与最早退出</h2><div class="microchart" id="catalystExitChart"></div><p class="copy">假设开盘买入，按下一交易日开盘计算最早可卖毛收益。开盘价不保证真实成交，次日跌停开盘占比另列在表中。</p></section></div>'+
 section('按开盘缺口分层',table(['开盘缺口','个股日','交易日','平均开幅','开盘至收盘均值','开盘至收盘中位数','收盘 ≤ 前收','下一日开盘退出均值','次日跌停开盘'],srows)+note('强高开组在前收口径下大多仍收红，前收持有人和开盘追入者的损益并不相同。对追入者，T+1 把当日冲高回落变成隔夜暴露。'))+
 section('同日、同板别、同前五日涨幅的配对',table(['样本年份与口径','可比日期','匹配单元','可比单元内总股次','日内收益差','95% 区间','次日开盘收益差','95% 区间'],matchRows)+
 note('高开组为开盘缺口 ≥5%，参照组为 0 至不足 3%。基础匹配控制交易日、10% 或 20% 涨幅制度和前五日涨幅档。后两行再控制前一日成交额在当日同板别的横截面五分位，覆盖会收窄。区间按五个连续交易日成块抽样。'+y+' 年大幅高开组开盘至收盘均值 '+ptext(z['5至7'].intraday_mean)+'（缺口 5–7%），缺口 ≥7% 均值 '+ptext(z['≥7'].intraday_mean)+'，最早退出均值 '+ptext(z['≥7'].open_buy_next_open_mean)+'。'))+
 section('强高开后的回落比例',table(['年份','开盘 ≥3% 样本','收盘低于开盘','收盘跌回前收','日内跌幅 ≤−3%','开盘买入至次日开盘'],['2025','2026'].map(k=>{let a=catalystData.reversal_proxy[k];return [k,num(a.gap_ge3_n),rate1(a.close_below_open_pct),rate1(a.close_at_or_below_preclose_pct),rate1(a.intraday_down3_pct),ptext(a.open_buy_next_open_mean)]}))+note('该统计把所有市场状态混在一起，不能直接当作单次重大利好事件的失败率。'))+
 section('<span id="policyHead">可核对的政策与催化案例</span>', '<p class="call"><b>'+esc(caseObj.title)+'</b>　公开时间 '+esc(caseObj.published)+' '+esc(caseObj.published_time)+'，首个观察交易日 '+esc(caseObj.first_session)+'。'+esc(caseObj.interpretation)+'</p>'+'<div class="caseRoll">'+table(['交易日','固定观察组','有效成分数','组内平均开幅','组内开盘至收盘','组内收盘对前收','收红家数比例','组内周期 / 市场周期'],eventRows)+'</div>'+note('剔除开在限价和数据不足的个股，表内统计为剩余成员等权。固定观察组的成分和行业边界不等同全市场申万行业。表中的开幅、日内和收盘数由个股日线等权重算，周期标签来自看板模型。')+(sourceLinks?'<p class="copy">原始文件与交易日安排　'+sourceLinks+'</p>':''))+
 section('A 股“利好兑现”检查顺序',[
 ['先验消息真假与落点','公告原文、政策正文、公司业务/收入占比、订单金额和兑现期限。概念映射越间接，越不能把题材共振当作业绩。'],
 ['再估计消息前的拥挤','滚动观察前 5/20 日涨幅、连板高度、同题材涨停扩散、核心相对容量股的溢价，以及消息前是否已有媒体预热。'],
 ['开盘只当首轮报价','记录开盘缺口在相同板别、相同市场状态中的历史分位，同时看竞价成交额、未匹配量和开盘一刻的板块广度。大幅高开表示预期已经抬高。'],
 ['验证承接是否扩散','观察 09:45、10:30、午后和收盘。龙头、中军、低位首板、同主题上涨占比与成交额集中度同步跟踪。只有单个前排强、容量和广度走弱时，标记为“前排抱团、板块承接不足”。'],
 ['把 T+1 和限价写进退出路径','当天买入无法当天卖出。若收盘跌回开盘，实际风险要看次日集合竞价、是否跌停开以及可成交性。研究以次日开盘作代理，不当成保证成交。'],
 ].map(([a,b])=>'<article class="checkrow"><b>'+a+'</b><p>'+b+'</p></article>').join(''))+
 section('反直觉的解读规则',table(['可观察组合','盘面解释','需要看到的后续确认'],[
 ['好消息 + 前期大涨 + 高开极端 + 龙头/中军开盘后走弱','兑现风险升高，开盘已包含大量乐观预期','同题材回流、核心重新站稳和次日承接，否则降为冲高兑现'],
 ['好消息 + 前期涨幅一般 + 中等高开 + 龙头与容量同步','新增信息可能仍未被充分定价','观察扩散面和收盘强度，避免只因公告标题追单'],
 ['好消息 + 市场处于退潮 + 只有一只逆势强','个股独立强势或短暂避险，无法确认新主线','至少跨日验证同题材梯队与中军，原主线负反馈停止扩散'],
 ['利好兑现后快速回落，但题材广度与成交额持续扩展','可能是高位换手或核心分歧，不能只凭第一波回撤定性','分时回落低点抬高、容量承接、收盘有效修复和隔日溢价'],
 ]))+
 note('业绩预告按公告可见时间匹配。全市场高开样本没有新闻标签。两类研究均缺少市场一致预期和真实竞价订单簿，不能证明消息或具体交易主体导致回落。')+
 '<details><summary>样本与统计口径</summary><p class="copy">'+esc(catalystData.definitions.price_proxy)+' '+esc(catalystData.definitions.t1_exit)+' '+esc(catalystData.definitions.matching)+'</p><p class="copy">'+esc(catalystData.definitions.limitations)+'</p><p class="copy">2026 截止 '+catalystData.period[1]+'。事件案例按官方网页日期和公告时刻映射，节假日期间的多重信息不强行分离。区间描述样本内不确定性，未对所有探索指标做显著性校正。</p></details>'
 drawForecast()
 microChart('catalystGapChart',bins,[{name:'开盘至收盘均值',data:bins.map(b=>z[b].intraday_mean),zero:true}],'%',false)
 microChart('catalystExitChart',bins,[{name:'开盘买入至次日开盘',data:bins.map(b=>z[b].open_buy_next_open_mean),zero:true}],'%',false)
}
function labNote(){
 return '<details><summary>研究样本与计算限制</summary><p class="copy">年度日线覆盖 2025 年至 2026 年 11 月 20 日共 '+labData.base[2]+' 个交易日，保留 '+num(labData.base[0])+' 条去重的股票日期事件，'+num(labData.base[1])+' 个证券代码。日均样本范围为 '+labData.base[3]+' 至 '+labData.base[4]+' 只。固定股票池存在存续偏差，未认证逐日可得性。股票代码、上市状态与参考价格按历史数据过滤，特殊事项可能漏筛。</p><p class="copy">次日按开盘基准观察，剔除开在涨跌停的证券。退出从再下一交易日开盘算起，遇无有效开盘或跌停开盘顺延，最多五次。以参考前收衔接分红送转。连续五日区块抽样 1,200 次，区间描述样本波动，未对全部探索分组做显著性校正。开盘价可能无法成交。毛收益未计佣金、冲击和税费，退出延迟也不等同实际卖单无法成交。</p></details>'
}
function exportStudy(){
 if(researchMode===4)return excel([['年份','维度','组别','样本数','退出数','日数','次日开幅%','退出均值%','亏损至少5%占比','再板比例'],...Object.entries(microData.byYear[studyYear].panels[microGroup].stats).map(([k,v])=>[studyYear,microGroup,k,v.n,v.closed,v.days,v.gap,v.gross,v.risk,v.again])],'封板与竞价')
 if(researchMode===5)return excel([['观察时段或项目','核验要点'],...[...document.querySelectorAll('#labBody .checkrow')].map(r=>[r.querySelector('b').textContent,r.querySelector('p').textContent]),[],['信号日期','组别','原领涨股','候选','两日结果'],...['2025','2026'].flatMap(y=>resolvedHandoffs(y).map(z=>[dates[z.i],z.theme,name(z.old),name(z.new),z.outcome.judge]))],'短线观察框架')
 if(researchMode===6){
  const c=catalystData.cases.find(x=>x.id===catalystCase)||catalystData.cases[0]
  return excel([...forecastExport(),['价格代理年份',...['开盘缺口','样本数','日内均值','次日开盘退出均值','收盘不高于前收比例']],...catalystData.gap_bins.map(b=>[catalystYear,b,catalystData.years[catalystYear][b].n,catalystData.years[catalystYear][b].intraday_mean,catalystData.years[catalystYear][b].open_buy_next_open_mean,catalystData.years[catalystYear][b].close_below_preclose]),[],['事件日期','观察组','成分数','平均开幅','开盘至收盘','对前收','上涨占比','组周期','市场周期'],...c.rows.map(x=>[x.day,x.theme,x.n,x.open_gap,x.intraday,x.close_return,x.breadth_up,x.cycle_state,x.market_phase])],'利好兑现观察')
 }
 const a=labData.table[studyYear][studyBoard]
 if(researchMode===0)return excel([['组别','信号期','板别','信号数','开盘参与数','已退出数','当日浮动%','退出前毛收益%','扣费后%','大亏率%','延迟数','未完成数','日均%','对基准超额百分点'],...Object.entries(a).map(([k,x])=>[groupName(k),labelYear(studyYear),studyBoard||'沪深',x.n,x.ok,x.sale,x.sameIntra,x.gross,x.gross==null?null:fmt(x.gross-friction/100,3),x.loss,x.delayed,x.missing,x.dayAvg,x.excess])],'接力实证')
 if(researchMode===1)return excel([['时段','匹配对象','共同日','晋级差','大亏差','平均收益差','大亏差区间下限','上限'],...studyPeriods.map(y=>{let p=robustData.results[y].pairs[studyPair][strictMatch];return [labelYear(y),studyPair,p.n,p.hit.delta,p.large.delta,p.gross.delta,...p.large.interval]})],'接力配对')
 if(researchMode===2)return excel([['环境','天数','情绪上升','开盘后接力盈利日','上升但接力未赚','接力日均%'],...Object.entries(robustData.results[studyYear].market).map(([k,x])=>[k,x.n,x.moodUp,x.moneyUp,x.disagreement,x.mean.gross])],'情绪与收益')
 const c=robustData.cases[caseKey];return excel([Object.keys(c[0]),...c.map(x=>Object.values(x))],caseKey)
}
