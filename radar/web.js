// The current overview is self-contained. Other dates use the exact matching archive.
(function(){
 const hint=document.getElementById('loading')
 let pending=null,wait=false,ready=false
 const source=hint.dataset.archive
 const engine=new Promise((resolve,reject)=>{
  const script=document.createElement('script')
  script.src='echarts.min.js'
  script.onload=resolve
  script.onerror=()=>reject(new Error('图表资源加载失败'))
  document.head.append(script)
 })
 const icons=document.createElement('script')
 icons.src='lucide.min.js'
 icons.onload=()=>window.lucide?.createIcons()
 document.head.append(icons)
 function status(message){
  hint.textContent=message
  hint.hidden=!message
 }
 async function hydrate(){
  const res=await fetch(source,{signal:AbortSignal.timeout(30000)})
  if(!res.ok)throw Error('历史数据暂时不可用')
  const full=await res.json()
  if(full.date!==B.days.at(-1)[0])throw Error('历史日期不一致，请刷新页面')
  for(const key of ['lab','robust','micro'])Object.assign(B[key],full[key])
  for(const key of ['cycle','ts','rets'])B[key]=full[key]
  ready=true
 }
 const archive=()=>pending??=(hydrate().catch(err=>{pending=null;throw err}))
 let ticket=0,chartReady=false,chartFailed=false
 engine.then(()=>{
   chartReady=true
   if(!wait&&tab===0){emotion();drawTape()}
 }).catch(()=>{chartFailed=true;status('图表加载失败，请刷新重试。')})
 window.pendingView=(view,index,last)=>{
  const token=++ticket
  const needsHistory=!ready&&(index!==last||[1,6,8].includes(view))
  const needsChart=!chartReady&&view!==0&&view!==4
  if(!needsHistory&&!needsChart){wait=false;status(chartFailed?'图表加载失败，请刷新重试。':'');return false}
  wait=true
  status('正在载入'+(needsHistory?'历史明细':'图表')+'…')
  Promise.all([needsHistory?archive():null,needsChart?engine:null]).then(()=>{
   if(token===ticket){wait=false;render()}
  }).catch(()=>{
   if(token===ticket){wait=false;status('加载失败，请重选页面或刷新重试。')}
  })
  return true
 }
 // Background fetch is optional. Explicit navigation always takes priority.
 window.addEventListener('load',()=>{
  if(navigator.connection?.saveData)return
  const warm=()=>{if(!document.hidden&&!ready)archive().catch(()=>{})}
  if(window.requestIdleCallback)requestIdleCallback(warm,{timeout:1800})
  else setTimeout(warm,600)
 },{once:true})
})()
