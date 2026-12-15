function ret(s,j,n){
 let a=B.rets[s].slice(j+26-n,j+26)
 return a.some(x=>x==null)||a.length!==n?null:(a.reduce((k,t)=>k*(1+t/100),1)-1)*100
}
function dist(){
 let e=B.events.filter(v=>year==0||v[0].startsWith(year))
 let pick=e.filter(v=>v[3]>=cut),ref=e.filter(v=>v[3]<cut)
 const fraction=arr=>arr.length?fmt(100*arr.filter(v=>v[5]<=-5).length/arr.length)+'%':'—'
 function stats(title,p){let five=p.map(a=>a[6]).filter(v=>v!=null)
 return [title,p.length,p.filter(v=>v[5]<=-5).length,fraction(p),paint(med(p.map(v=>v[5]))),p.filter(v=>v[5]>0).length,paint(med(five)),five.length]}
 let bucket=[0,5,10,15,20,25,30].map(v=>e.filter(r=>r[3]>=v&&(v==30||r[3]<v+5)))
 let ext=pick.filter(t=>segment===0||segment===1&&t[5]<=-5||segment===2&&t[5]>0).sort((a,b)=>b[0].localeCompare(a[0]))
 $('main').innerHTML=head('龙头领先多少，次日更容易补跌？','中军近五日均值小于 0，前期领涨股近十日涨幅至少 5%。同板块信号间隔至少五个交易日。',false)+
 '<div class="row gap">'+ysel()+'<div class="ctrl"><label for="cut">领先至少 <strong id="cv">'+cut+'</strong> 个百分点</label><div style="width:175px"><input type="range" id="cut" min="5" max="40" step="1" value="'+cut+'" oninput="document.getElementById(\'cv\').textContent=this.value" onchange="cut=+this.value;render()"></div></div></div>'+
 '<div class="metrics">'+metric('高偏离样本',pick.length+'<em>次</em>','合计 '+e.length+' 次合格观察')+metric('次日跌幅 ≥ 5%',fraction(pick),pick.filter(x=>x[5]<=-5).length+' 次 · 高偏离组')+metric('低于阈值的参照组',fraction(ref),'次日跌幅 ≥ 5% · '+ref.length+' 次观察')+metric('高偏离组次日上涨',pick.filter(x=>x[5]>0).length+'<em>次</em>','次日涨幅中位数 '+pct(med(pick.map(a=>a[5]))))+'</div>'+
 '<div class="split"><div><h2>次日跌幅达到 5% 的样本比例</h2><div class="chart" id="c1"></div><small>横轴为五日收益差，单位为百分点，区间含左端不含右端。柱顶显示样本数。</small></div><div><h2>最近的高偏离案例</h2><p class="note">收盘信号日 · 固定观察池</p>'+table(['日期','领涨股','偏离','次日'],pick.slice().sort((a,b)=>b[0].localeCompare(a[0])).slice(0,6).map(a=>[a[0],name(a[2]),fmt(a[3]),paint(a[5])]))+'</div></div>'+
 '<section><h2 class="gap">同一阈值的跨年对照</h2>'+table(['年份 / 领先幅度','次数','次日跌幅 ≥ 5%','占比','次日中位数','次日上涨','后五日中位数','五日有效数'],['2026','2025'].flatMap(y=>[stats(y+'　≥ '+cut,B.events.filter(x=>x[0].startsWith(y)&&x[3]>=cut)),stats(y+'　< '+cut,B.events.filter(x=>x[0].startsWith(y)&&x[3]<cut))]))+
 '<p class="note">仅含次日已收盘的案例。五日收益按信号日收盘至第五日收盘，窗口不完整则剔除。当前样本内探索，不代表预测概率，不能据此推断下单机制。</p></section>'+
 '<section><div class="row gap"><h2>高偏离明细 · '+ext.length+' 次</h2>'+buttons([[0,'全部'],[1,'次日跌幅 ≥ 5%'],[2,'次日上涨']],segment,'setSegment')+'</div>'+table(['信号日','主题','领涨股','偏离 / 点','中军五日','下一交易日','次日表现','后五日'],ext.map(a=>['<button onclick="jump(\''+a[1]+'\','+dates.indexOf(a[7])+')">'+a[0]+'</button>',a[1],name(a[2]),fmt(a[3]),paint(a[4]),a[7],paint(a[5]),paint(a[6])]))+'</section>'
 let c=draw('c1',['0–5','5–10','10–15','15–20','20–25','25–30','30+'],[['样本内占比',bucket.map(p=>p.length?+parseFloat(fraction(p)):null),{type:'bar',barMaxWidth:55,label:{show:true,position:'top',color:'#526467',formatter:v=>bucket[v.dataIndex].length+' 次'},itemStyle:{color:v=>[0,5,10,15,20,25,30][v.dataIndex]>=cut?'#bc6048':'#42867e'}}]],{min:0,unit:'%'})
 c.setOption({legend:{show:false},grid:{top:32,left:44},xAxis:{boundaryGap:true,axisLabel:{interval:0,rotate:innerWidth<550?40:0}},yAxis:{scale:false,max:v=>Math.ceil(v.max*1.2)+1}})
}
function minutes(){
 let all=B.mins
 if(!all.length){$('main').innerHTML='<section>当日分时数据不完整，本页暂停计算。</section>';return}
 let a=zoom===0?all.slice(0,31):all,f=B.focus,pt=f.map(k=>B.price[k].at(-2)),base=f.map(k=>B.price[k].at(-6)),rs=(row,b)=>b.map((p,i)=>(row[i+1]/p-1)*100),gap=row=>{let x=rs(row,base);return x[0]-avg(x.slice(2,5))},gs=a.map(r=>gap(r)),sel=a.filter((x,i)=>['09:30','09:35','09:36','09:37','09:38','09:39','09:40','09:41','09:44','09:49','10:00','10:30','11:30','13:30','14:30','15:00'].includes(x[0])||i===a.length-1)
 let plunge=k=>all.slice(1).map((x,i)=>[x[0],100*(x[k]/all[i][k]-1)]).sort((a,b)=>a[1]-b[1])[0]
 let m=plunge(1),n=plunge(2)
 $('main').innerHTML=head('高位股急跌与板块承接',dates[L]+'　·　'+all[0][0]+' 至 '+all.at(-1)[0]+'　·　1 分钟末价',false)+
 '<div class="row gap"><h2>常山北明与华东重机</h2>'+buttons([[0,'开盘 30 分钟'],[1,'全部分时']],zoom,'toggleZoom')+'</div>'+
 '<div class="metrics">'+metric('常山北明最大单分钟跌幅',paint(m[1]),m[0]+' 分钟末')+metric('华东重机最大单分钟跌幅',paint(n[1]),n[0]+' 分钟末')+metric('常山北明开盘领先中军',fmt(gs[0],2),'相对 '+dates[L-5]+' 收盘 · 百分点')+metric(a.at(-1)[0]+' 领先中军',fmt(gs.at(-1),2),'较开盘 '+sig(gs.at(-1)-gs[0])+' 个百分点')+'</div>'+
 '<div class="grid2"><div><section><h2>相对昨收的分时涨跌幅</h2><div id="c1" class="chart big"></div></section></div><div><section><h2>常山北明领先中军的幅度 · 百分点</h2><div id="c2" class="chart big"></div></section></div></div>'+candidate()+'<p class="call">中军固定为拓维信息、华胜天成、四川长虹。华东重机单独对照。分钟末价无法识别秒级订单、交易账户或策略阈值。</p>'+
 table(['时间',...f.map(name),'领先 / 点'],sel.map(a=>[a[0],...a.slice(1).map(p=>fmt(p,2)),fmt(gap(a),2)]))
 let series=[0,1,2,5].map((i)=>[i===2?'中军均值':name(f[i]),a.map(row=>{let x=rs(row,pt);return +fmt(i===2?avg(x.slice(2,5)):x[i],2)})])
 draw('c1',a.map(r=>r[0]),series,{unit:'%',right:24})
 draw('c2',a.map(r=>r[0]),[['五日偏离',gs.map(g=>+fmt(g,2)),{areaStyle:{opacity:.08},markLine:{symbol:'none',silent:true,label:{show:false},data:[{yAxis:20}]}}]],{right:24})
}
function toggleZoom(i){zoom=i;render()}
