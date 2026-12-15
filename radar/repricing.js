// Post-close tape and timestamped public disclosures. Kept separate from the model response.
const tape=B.intraday
const hasTape=()=>live()&&tape?.day===dates[day]&&!B.partial
const isDec15=()=>hasTape()&&dates[day]==='2026-12-15'
const tapeGroups=[['gap','普通高开 ≥3%'],['previous','昨日涨停'],['openingCap','涨停开盘']]
let tapeView=0
const stampMinute=t=>t==='0930'?'开盘':t.slice(0,2)+':'+t.slice(2)
const pdf=(id,label)=>'<a rel="noopener noreferrer" target="_blank" href="https://pdf.dfcfw.com/pdf/H2_AN'+id+'_1.pdf">'+label+' ↗</a>'
function sparkTape(id,lines){
 if(!$(id))return
 let c=draw(id,tape.times.map(stampMinute),lines.map(([label,arr,k,col,dash])=>[label,arr.map(a=>a[k]==null?null:+fmt(a[k],2)),{showSymbol:true,symbol:'circle',symbolSize:5,lineStyle:{width:2.3,color:col,type:dash?'dashed':'solid'},itemStyle:{color:col},connectNulls:false}]),{unit:'%',right:23})
 c.setOption({grid:{left:44},yAxis:{axisLine:{show:false}},series:[{markLine:{silent:true,symbol:'none',label:{show:false},lineStyle:{color:'#96a8a8',type:'dotted'},data:[{yAxis:0}]}}]})
}
function setTapeView(x){tapeView=x;render()}
function drawTape(){
 if(!hasTape())return
 const a=tape[tapeGroups[tapeView][0]]
 sparkTape('tapePlot',[['相对前收',a,'r','#ad4a35'],['相对开盘',a,'intra','#157665']])
}
function tapeHome(){
 if(!hasTape())return ''
 const [key,label]=tapeGroups[tapeView],a=tape[key],v=a.at(-1),b=a[0]
 const members=tape.rosters[key]
 const nowText=[
 '高开的价格优势在集合竞价已经形成。开盘后多数回落，仍有 '+v.diff+' 只收红却低于开盘。',
 '观察昨日涨停的隔夜溢价与今天开盘后表现。收盘仍封涨停 '+v.sealed+' 只，封板率和接力盈亏要分开读。',
 '开在涨停价的 '+v.n+' 只中，收盘仍封 '+v.sealed+' 只。封死时可能买不到，能成交的往往已开板。'][tapeView]
 const z=catalystData.transmission['2026'].hit
 return section('开盘以后，谁在亏钱？',
 '<div class="tapeGrid"><div><div class="row"><b>'+label+' · '+v.n+' 只</b>'+buttons(tapeGroups.map(([k,n],i)=>[i,n]),tapeView,'setTapeView')+'</div><div id="tapePlot" class="tapechart"></div></div>'+
 '<div class="tapeText"><div class="tapeStats">'+[['平均开幅',paint(b.r)],['开盘到收盘',paint(v.intra)],['低于开盘',v.red+' / '+v.n],['日内跌 ≥3%',v.loss+' / '+v.n]].map(([a,b])=>'<div>'+small(a)+'<strong>'+b+'</strong></div>').join('')+'</div>'+
 '<p>'+nowText+'</p>'+(isDec15()?'<p><b>次日先看修复的质量。</b> 今年截至 11 月 20 日，'+z.days+' 次高开股集中回落后，次日情绪分上升 '+z.improved+' 次，其中 '+z.mixed+' 次接力组开盘后仍亏。观察今日涨停股次日开盘后能否转正，跌停能否少于 '+G.今日跌停.n+' 家。</p>':'')+'</div></div>'+
 '<div class="tapeRank">'+['电力','机器人','半导体','华为算力'].map(k=>{let z=tape.themes[k],e=z.at(-1);return '<div>'+link(k)+'<span>'+tapeLabel(z)+'</span><b>'+paint(e.intra)+'</b></div>'}).join('')+'</div>'+
 '<details class="roster"><summary>查看'+label+'名单与八个时点 · 按开盘后涨跌排序</summary>'+
 tapeTable(a)+'<div class="caseRoll">'+table(['证券','开幅','收盘对前收','开盘至收盘','昨日涨停','收盘状态'],members.map(q=>[esc(q.name)+' '+small(q.s),paint(q.gap),paint(q.r),paint(q.intra),q.prior?'是':'否',q.sealed?'涨停':q.intra<=-3?'日内跌 ≥3%':q.r>0&&q.intra<0?'收红低于开盘':'—']))+'</div></details>'+
 note('图中两条线分别以昨收、今日开盘为基准，底部四组显示开盘至收盘。普通高开剔除涨停开盘，昨板与两组可能重合。沪深筛选 '+num(tape.n)+' 只。分时是价格观察，未判定个股是否有利好。'),
 '<button class="flatLink" onclick="labGo(6)">查看公告实证与次日反馈 '+icon('arrow-up-right')+'</button>')
}
function tapeLabel(z){
 let b=z[0],e=z.at(-1)
 if(b.r>=2&&e.intra<=-1)return '高开回落'
 if(b.r<0&&e.r>0&&e.intra>=1)return '低开转强'
 if(e.intra>=1&&e.above>=e.n*.6)return '开盘后扩散'
 if(e.intra<=-1&&e.red>=e.n*.7)return '多数走低'
 if(e.r>0&&e.intra<0)return '收红但回落'
 if(e.r<=0&&e.intra>0)return '回升未翻红'
 return e.intra>0?'温和回升':'承接偏弱'
}
function groupTape(k){
 if(!hasTape()||!tape.themes[k])return ''
 let z=tape.themes[k],d=z.at(-1),a=z[0],n=z[4],cs=B.ts[k][day][6],capUp=cs.filter(c=>ret(c,day,1)>0).length
 const checks={
 '机器人':'五只封板推动上涨面扩散。华东重机跌停把三中军均值拉低，另两只收涨。后续看中军能否保持多数上涨、换手后前排能否带出新首板。',
 '电力':'开盘两只涨停，到收盘组内只剩一只封板。大连热电晋级，但有四只收盘低于开盘。再高开时重点看半小时后能否守住开盘均价。',
 '华为算力':'浙大网新开在涨停价，收盘相对开盘跌 7.02%。若仅它独强，中军和组内过半成员没有跟上，仍按退潮中的个股分化处理。',
 '半导体':'早盘从低开转强，收盘九只全涨。次日若中军维持非负且至少五只收涨，支持修复延续。若只剩个股冲高，降低对扩散的判断。',
 '光通信':'光迅科技领先太辰光，组内午后才扭转开盘后的亏损。接下来两个交易日仍要同时看候选、原龙和跟随者。'}
 return section('当天八个时点 · '+tapeLabel(z),'<div class="tapeGrid"><div><div class="tapechart" id="sectorTape"></div></div><div class="tapeText">'+
 '<p>组内平均开幅 '+paint(a.r)+'，开盘到收盘 '+paint(d.intra)+'。午间有 '+n.above+' 只高于开盘，收盘为 '+d.above+' 只。'+d.red+' 只低于开盘，其中 '+d.loss+' 只日内跌幅至少 3%。</p>'+
 '<p>中军 '+capUp+'/'+cs.length+' 上涨。'+cs.map(c=>name(c)+' '+paint(ret(c,day,1))).join('，')+'。</p>'+
 (isDec15()&&checks[k]?'<p><b>验证重点</b>　'+checks[k]+'</p>':'')+'</div></div>'+
 '<details><summary>分时广度、封板与损益明细</summary>'+tapeTable(z)+'</details>',small('三条线均相对前收 · 前收选定领涨股和中军'))
}
function tapeTable(z){
 return table(['时点','有效数','对前收','对开盘','收红','高于开盘','低于开盘','日内跌 ≥3%','封板'],z.map(q=>[stampMinute(q.t),q.n,paint(q.r),paint(q.intra),q.up,q.above,q.red,q.loss,q.sealed]))
}
function drawGroupTape(k){
 if(!hasTape()||!tape.themes[k])return
 const z=tape.themes[k]
 sparkTape('sectorTape',[[name(now(k).leader),z,'lead','#ae4135'],['中军均值',z,'cap','#127361',true],['全组均值',z,'r','#305ba5']])
}
function decEvidence(){
 if(!isDec15())return ''
 return section('公告到盘口 · 先核实增量，再看价格反应','<div class="matrix">'+
 sentence('华新精科 · 消息重复，股价仍强','12 月 9 日的'+pdf('202612091832524846','提议')+'与 14 日晚的'+pdf('202612141832706104','回购预案')+'同为 2,500 万至 5,000 万元，用于股权激励或员工持股。'+pdf('202612141832706098','风险提示')+'称前三季度相关机器人应用营收占比不足 0.6%。今日五板，价格强度与利润贡献分开判断。')+
 sentence('浙大网新 · 高开后失去优势','14 日晚'+pdf('202612141832699969','风险提示')+'称智算云前三季度收入同比降 6.71%，业务仍亏损。涨停价 9.83 元开盘，收盘 9.14 元，涨 2.24%，组内无人高于开盘。暂未确认接替。')+
 sentence('华东重机 · 时间线排除误读','14 日晚'+pdf('202612141832698072','发行上市公告书')+'所述新增股份预计 12 月 21 日上市，并有六个月限售期。不能用这批新股当日抛售解释今天的跌停。')+
 '</div>'+note('12 月 15 日复盘选例。公告链接需联网，价格与消息并列展示，无法识别下单主体或因果。'))
}
const eventSets=[
 ['前期涨幅',['20日<20%','20日≥20%','已涨<10%','已涨≥10%','60日<50%','60日≥50%'],['20日低','20日高','5日低','5日高','60日低','60日高']],
 ['业绩类型',['翻倍且高开','其他增长且高开','扭亏且高开'],['翻倍','其他增长','扭亏']],
 ['前日情绪',['上日退潮或冰点','上日震荡或分歧','上日修复或升温'],['退潮等','震荡等','修复等']],
 ['涨幅制度',['10%板','20%板'],['10%板','20%板']],
 ['高开幅度',['高开≥3%','高开≥5%','高开≥7%'],['≥3%','≥5%','≥7%']],
 ['报告期',[],['年报','一季','半年','三季']]]
let eventSet=0
function setEventSet(x){eventSet=x;render()}
const forecastKey=k=>({'已涨<10%':'前 5 日 <10%','已涨≥10%':'前 5 日 ≥10%','上日退潮或冰点':'前日退潮 / 冰点 / 弱势','上日修复或升温':'前日修复 / 升温 / 高潮','上日震荡或分歧':'前日震荡 / 分歧'}[k]||k)
function forecastKeys(){return eventSet===5?Object.keys(catalystData.forecasts.years[catalystYear].groups).filter(k=>/^20..-/.test(k)):eventSets[eventSet][1]}
function forecastIntro(){
 const f=catalystData.forecasts,yr=f.years[catalystYear],g=yr.groups,b=g['高开≥3%'],all=f.years['合计'],q=all.groups['高开≥3%'],m=all.control,tx=catalystData.transmission[catalystYear],hi=g['20日≥20%'],lo=g['20日<20%']
 const hc=yr.heatcheck['同日同板同开幅']
 const hints=[
 '高低两组的分界分别为前 20 日涨 20%、前 5 日涨 10%、前 60 日涨 50%。均算到前收，高组含边界。数据不足的事件不归组。2025 年 60 日可分组 '+(f.years['2025'].groups['60日<50%'].n+f.years['2025'].groups['60日≥50%'].n)+' 次。',
 '翻倍要求上年盈利，且预告归母净利润同比增幅下限至少 100%。低基数可造成高增速，扭亏另列。',
 '只用公告对应交易日前一日收盘可见的阶段。消息密集日会放大少数日期的影响，勿把阶段差异归因于某个变量。',
 '同样下跌 3%，在 10% 和 20% 限幅股票中含义不同。不同板别的业务、波动率和市值结构也不相同。',
 '阈值逐级包含，三档不能加总。涨停开盘已剔除，极端高开在 20% 板更容易出现。',
 '按预告对应的财报期划分，年报多在次年预告。各季样本数量、消息和市场状态不同。']
 const row=(k,x)=>[esc(k),x.n,x.days,rate1(x.red),rate1(x.loss),paint(x.mean),paint(x.nxt),paint(x.exit),rate1(x.tail)]
 const headers=['样本','事件','交易日','低于开盘','日内跌 ≥3%','日内均值','至次日开盘','延迟后均值','退出亏 ≥5%']
 const feedback=(k,h)=>[k,h.days,h.improved,h.board_loss,h.mixed,paint(h.board),rangeText(h.board_ci),paint(h.new)]
 return '<div id="noticeStudy"><p class="summaryBand"><b>利好落地后，高开是否容易兑现？</b>　两年 '+q.n+' 次正向业绩预告且高开至少 3% 中，'+q.count+' 次收盘低于开盘，只有 '+rate1(q.back)+' 跌回前收或以下。高开让持有者和新参与者看到两种行情。正向预告不代表超出市场预期。</p>'+
 '<div class="readout">'+pushMetric(catalystYear+' · 正向预告高开',b.n+' 次',b.days+' 个交易日 · 排除限价开盘')+
 pushMetric('收盘相对前收',paint(b.hold),'平均开幅 '+pct(b.gap))+
 pushMetric('开盘到收盘',paint(b.mean),b.count+' 次收低 · '+rate1(b.red))+
 pushMetric('模拟退出亏 ≥5%',rate1(b.tail),'完整退出 '+b.exit_n+' 次 · 延迟 '+b.delayed+' 次')+'</div>'+
 section('同样是正向预告，风险集中在哪一组？',
 '<p class="copy">'+catalystYear+' 年，公告前 20 日已涨至少 20% 的 '+hi.n+' 次，模拟退出亏至少 5% 的占 '+rate1(hi.tail)+'。涨幅不足 20% 的 '+lo.n+' 次为 '+rate1(lo.tail)+'。'+(catalystYear==='2026'?'2025 年两组仅相差约 1 个百分点，跨年不稳定。':'2025 年高涨幅样本很少，2026 年差距更大。')+'</p>'+
 '<div class="microgrid"><div><h3>开盘后与隔夜退出的平均回报</h3><div id="noticeMean" class="microchart"></div></div><div><h3>亏损达到设定幅度的比例</h3><div id="noticeRisk" class="microchart"></div></div></div>'+
 table(headers,forecastKeys().map(k=>row(forecastKey(k),g[k])))+note(hints[eventSet]+' 日内按收盘相对开盘计算。模拟退出遇跌停开盘向后观察至多五个开盘日，未扣成本。')+
 (eventSet===0?note('再对照同日、同板别、同高开档的正向预告。'+catalystYear+' 年能匹配 '+hc.events+' 次先涨事件，分布在 '+hc.days+' 日。按日期等权，前 20 日涨幅高组减低组，退出亏至少 5% 的比例差 '+sig(hc.tail)+' 个百分点，95% 区间 '+rangeText(hc.tail_ci)+'。这是事后分组，无法排除行业、波动率及样本集中影响。'):''),
 buttons(eventSets.map(([s],j)=>[j,s]),eventSet,'setEventSet'))+
 '<details><summary>查看两年对照、限价开盘和同日配对</summary>'+
 table(headers,['2025','2026','合计'].map(k=>row(k,f.years[k].groups['高开≥3%'])))+
 note('公告分类共 '+num(f.counts['全部公告'])+' 条，合并有效行情后 '+num(all.n)+' 条。正向 '+all.eligible+' 条中，涨停开 '+all.cap+' 次（收盘未封 '+all.failed+' 次），跌停开 '+all.floor+' 次。普通开盘 '+all.groups['正向预告'].n+' 次，其中高开至少 3% 的 '+q.n+' 次纳入主表。')+
 note('同一交易日、板别、开幅档和前五日涨幅档，找到 '+m.n+' 个可比预告事件，分布在 '+m.days+' 日。相对未匹配到预告的高开股，按日期等权日内差 '+sig(m.intraday)+' 个百分点，95% 区间 '+rangeText(m.intraday_ci)+'。收低比例差 '+sig(m.red)+' 个百分点，区间 '+rangeText(m.red_ci)+'。对照可能另有消息，差异无法稳定区分于零。')+
 note('两年按日期等权，收低比例 '+rate1(q.red_day)+'，95% 区间 '+rangeText(q.red_ci)+'%。使用东方财富公告分类和业绩预告，过滤修正及歧义，以展示与入库较晚时间对齐前收至竞价前。'+q.dual+' 条有双时间戳，其余仅一项。预告未经审计，未核对市场一致预期。')+'</details>'+
 section('同一天，两份八倍以上预增，两种结果',
 '<div class="microgrid">'+sentence(pdf('202607031826696469','杭电股份 · 预增 852% 至 958%'),'开盘 '+paint(4.08)+'，收盘 '+paint(-10)+'。以开盘为基准，日内 '+paint(-13.53)+'，次日开盘 '+paint(-20.63)+'。')+sentence(pdf('202607051826728193','东方盛虹 · 预增 987% 至 1,195%'),'开盘 '+paint(4.78)+'，收盘 '+paint(10.04)+'。以开盘为基准，日内 '+paint(5.02)+'，次日开盘 '+paint(5.63)+'。')+'</div>'+
 note('2026 年 7 月 6 日主板事后对照，均为半年业绩预告。另见 '+pdf('202601281818506398','湖南白银')+'，1 月 29 日开盘到收盘涨 0.71%，次日跌停开盘，按顺延规则模拟退出为 −28.33%。三个选例都不能代表总体。'))+
 section('高开股集中回落后，次日情绪和接力如何变化？',
 '<p class="copy">高开至少 3% 且没有以涨停价开盘的股票达到 20 只，且其中至少一半从开盘跌 3% 以上（含 3%）。连续发生只取首日。次日情绪改善指情绪分上升，接力看信号日涨停股在下一交易日非限价开盘到收盘的等权收益。</p>'+
 table(['观察日','天数','情绪改善','接力亏','改善仍亏','接力均值','95% 区间','新高开组均值'],['2025','2026'].flatMap(k=>{const x=catalystData.transmission[k];return [feedback(k+' · 触发',x.hit),feedback(k+' · 未触发',x.other)]}))+
 note('2026 年有 20 次次日情绪改善，其中 7 次接力组仍亏。若再要求与 12 月 15 日同为分歧期，只剩 3 次，其中 2 次情绪升而接力亏，样本不足以预测下一天。')+
 '<details><summary>改变门槛后，'+catalystYear+' 年结果如何变化？</summary>'+table(['回落比例','天数','情绪改善','接力亏','改善仍亏','接力均值','95% 区间','新高开组均值'],Object.entries(tx.sensitivity).map(([k,q])=>feedback('≥'+k+'%',q)))+note('事后探索。触发日期为 '+tx.dates.join('、')+'。未触发组要求当天普通高开至少 20 只，连续触发的后续日不算入任一组。区间按五日区块抽样，少于 15 日不估计。')+'</details>')+
 '</div><h2 class="proxyTitle">全市场高开回落价格路径代理</h2>'
}
function drawForecast(){
 let g=catalystData.forecasts.years[catalystYear].groups,ks=forecastKeys(),labels=eventSets[eventSet][2]
 let line=(name,k)=>({name,data:ks.map(v=>g[v][k])})
 microChart('noticeMean',labels,[line('日内','mean'),line('模拟退出','exit')],'%',true)
 microChart('noticeRisk',labels,[line('日内跌 ≥3%','loss'),line('退出亏 ≥5%','tail')],'%',true)
}
function forecastExport(){
 const f=catalystData.forecasts.years
 return [['年份','正向预告高开≥3%分组','样本数','日内均值%','收低比例%','日内跌≥3%占比','至次日开盘%','模拟退出%','亏≥5%占比'],...['2025','2026','合计'].flatMap(y=>['高开≥3%',...forecastKeys().filter(k=>k!=='高开≥3%'&&f[y].groups[k])].map(k=>{let a=f[y].groups[k];return [y,forecastKey(k),a.n,a.mean,a.red,a.loss,a.nxt,a.exit,a.tail]})),[],['信号年','高开集中回落日','次日情绪改善','次日接力亏','情绪改善但接力亏','接力日均%'],...['2025','2026'].map(k=>{let a=catalystData.transmission[k].hit;return [k,a.days,a.improved,a.board_loss,a.mixed,a.board]}),[]]
}
let fallSet=0,fallYear=2026
function setFallSet(i){fallSet=i;render()}
function setFallYear(i){fallYear=i;render()}
const afterRows=()=>B.aftermath.filter(x=>x.i+5<=Math.min(day,B.endFull)&&(!fallSet||fallSet===1&&x.prior||fallSet===2&&x.k===theme))
function postBreak(){
 const a=afterRows(),f=a.filter(x=>!fallYear||x.date.startsWith(String(fallYear)))
 const n=f.length,z=f.filter(x=>x.leader[0]>0),bad=z.filter(x=>x.leader[4]<=0).length
 let all=['2025','2026','合计'].map(y=>{
   let s=a.filter(x=>y==='合计'||x.date.startsWith(y))
   return [y,s.length,new Set(s.map(x=>x.date)).size,paint(med(s.map(x=>x.leader[0]))),paint(med(s.map(x=>x.leader[4]))),paint(med(s.map(x=>x.middle[4]))),paint(med(s.map(x=>x.group[4]))),s.filter(x=>x.group[4]>0).length+' / '+s.length]
 })
 return section('龙头补跌后 · 锁定同一批股票跟踪五日',
 '<div class="row">'+buttons([[2026,'2026'],[2025,'2025'],[0,'两年']],fallYear,'setFallYear')+small('按补跌日分年 · 只用所选日已走完五天的样本')+'</div>'+
 (n?'<div class="tapeGrid"><div class="tapechart" id="afterPlot"></div><div class="tapeText"><p><b>'+n+' 次补跌，原龙次日上涨 '+z.length+' 次。</b> 其中 '+bad+' 次到第五日已回到补跌日收盘价或以下。</p><p>第五日有 '+f.filter(x=>x.middle[4]>0).length+' 次中军组合上涨，'+f.filter(x=>x.group[4]>0).length+' 次全组上涨。'+(n<15?'不足 15 次，只用于逐例回看。':'判断持续性，需同时观察原龙、中军及其他成员。')+'</p><p>每条线为各事件累计涨幅的中位数。补跌当天收盘归零，成员和中军名单在触发时锁定。</p></div></div>':note('此筛选暂无已完成五日观察的记录。'))+
 table(['信号年','事件','日期数','原龙次日','原龙五日','中军五日','全组五日','全组五日上涨'],all)+
 note('中军先掉队要求前一日同一原龙涨至少 2%、中军跌至少 1.5%、其此前五日为负且至多半数组员上涨。补跌要求昨日五日领先至少 10 点、中军五日为负、今日原龙跌至少 5%、上涨面至多 40%。同组间隔至少五个交易日，要求全组成分后五日数据完整。存在固定池、完整数据筛选和同日共振偏差。')+
 (n?'<details><summary>逐例回看 · '+n+' 次</summary>'+table(['补跌日','主题','原龙','当日','次日原龙','五日原龙','五日中军','五日全组'],f.slice().reverse().map(x=>['<button onclick="jump(keys['+keys.indexOf(x.k)+'],'+x.i+')">'+x.date+'</button>',x.k,name(x.s),paint(x.fall),paint(x.leader[0]),paint(x.leader[4]),paint(x.middle[4]),paint(x.group[4])]))+'</details>':''),
 buttons([[0,'全部补跌'],[1,'前日中军掉队'],[2,'仅'+theme]],fallSet,'setFallSet'))
}
function drawPostBreak(){
 if(!$('afterPlot'))return
 const f=afterRows().filter(x=>!fallYear||x.date.startsWith(String(fallYear)))
 draw('afterPlot',['补跌收盘','次日','第2日','第3日','第4日','第5日'],[['原龙','leader','#b04536'],['中军','middle','#2863a7'],['其余股','rest','#0c8065'],['全组','group','#956617']].map(([s,k,c])=>[s,[0,...[0,1,2,3,4].map(i=>+fmt(med(f.map(x=>x[k][i])),2))],{showSymbol:true,symbol:'circle',lineStyle:{color:c,type:k==='group'?'dashed':'solid',width:2},itemStyle:{color:c}}]),{unit:'%',right:25}).setOption({grid:{left:48}})
}
function postBreakExport(){
 return [[],['补跌日','主题','原龙','前日中军掉队','当日跌幅%','五日截止',...['原龙','中军','其余成员','全组'].flatMap(k=>[1,2,3,4,5].map(n=>k+'第'+n+'日累计%'))],...afterRows().map(x=>[x.date,x.k,name(x.s),x.prior?'是':'否',x.fall,x.end,...x.leader,...x.middle,...x.rest,...x.group])]
}
function breakFocus(){
 if(!isDec15())return ''
 const a=B.aftermath.filter(x=>x.prior&&x.date.startsWith('2026'))
 return section('12 月 16 日推演 · 先按分歧延续、局部修复观察',
 '<div class="matrix">'+
 sentence('修复扩散','09:45 和 10:30 对照今天 41 只涨停股。若次日非限价开盘者相对开盘的均值转正、跌停少于 31 家，且半导体中军非负、至少 5/9 上涨，再上调修复判断。')+
 sentence('只有局部反抽','指数或总情绪回升，但昨日涨停股开盘后继续亏，或仅常山北明上涨而中军和跟随股仍弱。保留分歧判断，继续看午后能否扩散。')+
 sentence('退潮加深','若华新精科开板后未能回封，机器人三中军中至少两只转跌，同时中位断板大跌扩散、跌停增加，主线也面临退潮风险。')+'</div>'+note('以上为收盘后的条件推演。观察时点、分组和门槛用于复盘，未在独立样本上验证。'))+
 '<p class="call"><b>中军掉队 → 原龙补跌</b>　今年连续出现这两个节点、且原龙未变并有五日后续数据的 '+a.length+' 次中，原龙次日收涨 '+a.filter(x=>x.leader[0]>0).length+' 次，板块到第五日仍高于补跌日收盘的仅 '+a.filter(x=>x.group[4]>0).length+' 次。样本很小。<button class="flatLink" onclick="fallSet=1;fallYear=2026;move(6)">查看五日轨迹 '+icon('arrow-up-right')+'</button></p>'
}
