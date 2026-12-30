/* All figures share a vector renderer. Coordinates and selection ids stay in source order. */
const ink=['#007d78','#bd6639','#426dc7','#8a5eb8','#bd4161','#4b8d43','#546478','#0d9ab9']
const uniq=vs=>[...new Set(vs)]
const finiteValues=vs=>vs.filter(Number.isFinite)
const spanOf=values=>values.reduce(([lo,hi],x)=>Number.isFinite(x)?[Math.min(lo,x),Math.max(hi,x)]:[lo,hi],[Infinity,-Infinity])
function autoDomain(values,pad=.07){
  let [lo,hi]=spanOf(values)
  if(!Number.isFinite(lo))return [0,1]
  if(hi===lo){const d=Math.abs(lo)*.05||1;return [lo-d,hi+d]}
  return [lo-pad*(hi-lo),hi+pad*(hi-lo)]
}
function axisTicks([lo,hi],count){
  const rough=(hi-lo)/count, base=10**Math.floor(Math.log10(rough))
  const step=[1,2,2.5,5,10].find(a=>a*base>=rough)*base
  if(!Number.isFinite(step)||step<=0)return []
  const start=Math.ceil(lo/step-1e-9)
  return Array.from({length:count+2},(_,i)=>Number(((start+i)*step).toPrecision(12))).filter(x=>x<=hi+step*1e-8)
}
const tickLabel=x=>Math.abs(x)>=1e5||Math.abs(x)>0&&Math.abs(x)<.0001?x.toExponential(2).replace(/\.?0+e/,'e'):fmt(x,7)
let plotSerial=0
const rendered=new Map()
function vectorPlot(c,{compact=false,width=880,height=420,yRange,xRange,focus,highlight}={}){
  const left=compact?72:108,right=32,bottom=compact?44:66,top=compact?26:31
  const w=width-left-right,h=height-bottom-top,id='p'+(++plotSerial)
  const domain=xRange||autoDomain(c.x,c.series.some(s=>s.dots||s.scatter) ? .014 : 0)
  const range=yRange||c.window||autoDomain(c.series.flatMap(l=>l.y))
  const [xmin,xmax]=domain, [ymin,ymax]=range
  if(![...domain,...range,xmax-xmin,ymax-ymin].every(Number.isFinite)||xmin>=xmax||ymin>=ymax)throw Error('坐标范围无效')
  const X=x=>left+(x-xmin)/(xmax-xmin)*w,Y=y=>top+(ymax-y)/(ymax-ymin)*h
  const loc=(x,y)=>Number(x.toFixed(3))+','+Number(y.toFixed(3))
  const line=(x,y,a,b,color='#e2e9eb',attr='')=>'<path d="M'+loc(x,y)+'L'+loc(a,b)+'" fill="none" stroke="'+color+'" '+attr+'/>'
  const text=(x,y,s,attr='')=>'<text x="'+x+'" y="'+y+'" '+attr+'>'+esc(s)+'</text>'
  const circle=(x,y,r,color,attr='')=>'<circle cx="'+x+'" cy="'+y+'" r="'+r+'" fill="'+color+'" '+attr+'/>'
  const box='<rect x="'+left+'" y="'+top+'" width="'+w+'" height="'+h+'"/>'
  let svg='<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="'+esc(c.title)+'" viewBox="0 0 '+width+' '+height+'" font-family="Segoe UI, Microsoft YaHei, sans-serif" font-size="'+(compact?13:15)+'" fill="#355064" text-anchor="middle"><title>'+esc(c.title)+'</title>'+
    '<rect width="100%" height="100%" fill="white"/><defs><clipPath id="'+id+'">'+box+'</clipPath>'+
    '<clipPath id="'+id+'neg"><rect x="'+left+'" y="'+Math.max(top,Y(0))+'" width="'+w+'" height="'+Math.max(0,top+h-Math.max(top,Y(0)))+'"/></clipPath></defs>'
  const imaginary=c.kind==='phonon'
  if(imaginary&&ymin<0)svg+='<g fill="#fff3f1" clip-path="url(#'+id+'neg)">'+box+'</g>'
  const yt=axisTicks(range,compact?4:7)
  // For small energy differences keep the original ordinate and print an explicit axis offset.
  const needOffset=yt.length>1&&Math.max(Math.abs(ymin),Math.abs(ymax))>1000*(ymax-ymin)
  const offset=needOffset?yt[0]:0
  if(needOffset)svg+=text(left,17,'y = '+offset+' + Δy','text-anchor="start" font-size="13"')
  for(const y of yt){
    const yLabel=tickLabel(Number((y-offset).toPrecision(5)))
    svg+=line(left,Y(y),left+w,Y(y))+text(left-10,Y(y)+5,yLabel,'text-anchor="end" font-size="'+(yLabel.length>=9?11:compact?12:14)+'"')
  }
  const labels=[]
  if(c.ticks?.length){
    for(const [i,label] of c.ticks){
      const px=X(c.x[i]);if(px<left-.001||px>left+w+.001)continue
      if(labels.length&&Math.abs(px-labels.at(-1)[0])<18){
        if(labels.at(-1)[1]!==label)labels.at(-1)[1]+=' | '+label
      }else labels.push([px,label])
    }
  }else{
    const ticks=axisTicks(domain,compact?4:6)
    const repeated=uniq(ticks.map(tickLabel)).length!==ticks.length
    for(const x of ticks)labels.push([X(x),repeated?fmt(x,12):tickLabel(x)])
  }
  for(const [px,label] of labels)svg+=line(px,top,px,h+top,c.ticks?.length?'#bccbd0':'#ecf0f3')+text(px,top+h+22,label)
  if(ymin<=0&&ymax>=0)svg+=line(left,Y(0),left+w,Y(0),'#738694','stroke-dasharray="5 4"')
  if(c.kind==='dos'&&xmin<=0&&xmax>=0)svg+=line(X(0),top,X(0),top+h,'#8392a2','stroke-dasharray="5 3"')
  const cuts=new Set(c.breaks||[])
  const seriesColor=j=>c.series[j].color||ink[c.series.length>10?0:j%ink.length]
  svg+='<g clip-path="url(#'+id+')" stroke-linejoin="round" stroke-linecap="round">'
  for(const [j,s] of c.series.entries()){
    if(s.hidden)continue
    const color=seriesColor(j),thick=c.series.length>10?1.35:2.3
    let d='',dots='',move=true
    for(let i=0;i<c.x.length;i++){
      const v=s.y[i]
      if(!Number.isFinite(v)){move=true;continue}
      const x=X(c.x[i]),y=Y(v)
      if(!s.scatter)d+=(move||cuts.has(i)?'M':'L')+loc(x,y)
      move=false
      if(s.scatter||s.dots||c.x.length===1)dots+=circle(x,y,s.size||3.6,imaginary&&v<0?'#d34546':color,'stroke="white" stroke-width=".8"')
    }
    const path=co=>'<path d="'+d+'" stroke="'+co+'" stroke-width="'+thick+'" fill="none" '+(s.dash?'stroke-dasharray="6 4"':'')+'/>'
    svg+='<g opacity="'+(focus!=null&&j!==focus ? .21 : 1)+'">'+(d?path(color)+(imaginary?'<g clip-path="url(#'+id+'neg)">'+path('#cf3b40')+'</g>':''):'')+dots+'</g>'
  }
  if(highlight){
    const [i,j]=highlight,v=c.series[j]?.y[i]
    if(Number.isFinite(v))svg+=circle(X(c.x[i]),Y(v),6,imaginary&&v<0?'#cf3b40':'#007d78','stroke="white" stroke-width="2"')
  }
  svg+='</g>'+line(left,top,left,top+h,'#4f6b7b')+line(left,top+h,left+w,top+h,'#4f6b7b')
  if(!compact)svg+=text(left+w/2,height-9,c.xlabel)+text(0,0,c.ylabel,'transform="translate(19 '+(top+h/2)+') rotate(-90)"')
  svg+='<g data-cursor="" style="display:none;pointer-events:none"><path stroke="#78909c" stroke-dasharray="3 3" fill="none"/><circle r="5" fill="#006d6a" stroke="#fff" stroke-width="2"/></g></svg>'
  return {svg,X,Y,width,height,left,top,w,h,seriesColor,domain,range}
}
const legend=(c,p)=>c.series.length<=10?'<div class="legend">'+c.series.map((l,i)=>'<span><i style="background:'+p.seriesColor(i)+'"></i>'+esc(l.name)+'</span>').join('')+'</div>':''
function mountPlot(id,c,options={}){
  const root=document.getElementById(id)
  const plot=vectorPlot(c,options)
  const {width,height,X,Y,left,top,w,h}=plot
  root.innerHTML='<div class="figure">'+plot.svg+'<div class="tooltip" hidden></div></div>'+(!options.noLegend?legend(c,plot):'')
  const svg=root.querySelector('svg'),cursor=svg.querySelector('[data-cursor]'),label=root.querySelector('.tooltip')
  rendered.set(id,{plot,c,options})
  function hide(){cursor.style.display='none';label.hidden=true}
  function nearest(e){
    const b=svg.getBoundingClientRect(),x=(e.clientX-b.left)/b.width*width,y=(e.clientY-b.top)/b.height*height
    if(x<left-6||x>left+w+6||y<top-6||y>top+h+6){hide();return}
    let best=null,dist=Infinity
    for(let i=0;i<c.x.length;i++){
      const px=X(c.x[i]),dx=(px-x)**2
      if(dx>dist||px<left-.01||px>left+w+.01)continue
      for(let j=0;j<c.series.length;j++){
        const s=c.series[j],v=s.y[i]
        if(!Number.isFinite(v)||s.hidden)continue
        const py=Y(v),d=dx+(py-y)**2
        if(py<top-.01||py>top+h+.01||d>=dist)continue
        dist=d;best={i,j,px,py,v}
      }
    }
    if(!best||dist>45**2){hide();return}
    const {i,j,px,py,v}=best
    cursor.style.display=''
    cursor.firstElementChild.setAttribute('d','M'+px+' '+top+'v'+h)
    cursor.lastElementChild.setAttribute('cx',px);cursor.lastElementChild.setAttribute('cy',py)
    label.innerHTML='<b>'+esc(c.series[j].name)+'</b>　'+fmt(v,12)+'<br>'+esc(c.coords?.[i]?'('+c.coords[i].map(t=>fmt(t,5)).join(', ')+')':'x = '+fmt(c.x[i],10))+'　#'+(i+1)
    label.hidden=false;label.style.left=Math.max(0,Math.min(b.width-label.offsetWidth,px/width*b.width+10))+'px'
    label.style.top=Math.max(0,py/height*b.height-label.offsetHeight-8)+'px'
    return best
  }
  svg.addEventListener('pointermove',nearest);svg.addEventListener('pointerleave',hide)
  svg.addEventListener('click',e=>{const hit=nearest(e);if(hit)options.onSelect?.(hit.i,hit.j)})
}
function chartTools(id){
  return flow(...['SVG','PNG','CSV','来源'].map(v=>btn(v,'plotExport',id+'|'+v,'tiny',v==='来源'?'graph':'')))
}
async function saveSvgPng(name,xml,w,h){
  const url=URL.createObjectURL(new Blob([xml],{type:'image/svg+xml;charset=utf-8'}))
  try{
    const img=new Image();img.src=url;await img.decode()
    const canvas=document.createElement('canvas');canvas.width=w*3;canvas.height=h*3
    canvas.getContext('2d').drawImage(img,0,0,canvas.width,canvas.height)
    const blob=await new Promise(resolve=>canvas.toBlob(resolve))
    if(!blob)throw Error('此浏览器未提供 PNG 编码')
    download(name+'.png',blob)
  }finally{URL.revokeObjectURL(url)}
}
function annotatedSVG(c,p,meta){
  const shown=c.series.map((l,i)=>l.hidden?'':l.name).filter(Boolean)
  const labels=shown.length<12?shown:[]
  const pad=labels.length?34*Math.ceil(labels.length/3):0
  const h=p.height+pad+70,w=p.width
  const inside=p.svg.replace('<svg ','<svg x="0" y="38" width="'+w+'" height="'+p.height+'" ')
  const keys=labels.map((n,i)=>'<g transform="translate('+(42+i%3*(w-50)/3)+','+(p.height+58+Math.floor(i/3)*34)+')"><rect width="17" height="4" fill="'+p.seriesColor(c.series.findIndex(s=>s.name===n))+'"/><text x="24" y="6">'+esc(short(n,26))+'</text></g>').join('')
  return '<svg width="'+w+'" height="'+h+'" viewBox="0 0 '+w+' '+h+'" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI, Microsoft YaHei, sans-serif" font-size="14" fill="#203c4b"><metadata>'+esc(JSON.stringify(meta))+'</metadata><rect width="100%" height="100%" fill="white"/><text x="40" y="27" font-size="18" font-weight="600">'+esc(short(c.title,70))+'</text>'+inside+keys+'<text x="40" y="'+(h-9)+'" font-size="12">'+esc(short((c.demo?'演示数据 · ':'')+(c.run||c.file||'本地诊断')+' · '+(c.note||'诊断图，未作科学验收'),100))+'</text></svg>'
}
actions.plotExport=async id=>{
  const [key,type]=id.split('|'),{plot:p,c,options}=rendered.get(key)
  const name=(c.demo?'演示-':'')+short(c.title,60)
  const meta={...provenance(c.task,c.run,c.refs),title:c.title,variant:c.variant,kind:c.kind,source:c.file,evidence:c.evidence,
    reference:c.reference,zero_eV:c.zero,break_before:c.breaks?.map(x=>x+1),ticks:c.ticks?.map(([i,s])=>[i+1,s]),
    x:c.xlabel,y:c.ylabel,domain:p.domain,range:p.range,diagnostic:c.note,highlight:options.highlight,demo:!!c.demo}
  if(type==='来源')return exportJSON(name+'-来源',meta)
  if(type==='CSV')return exportCSV(name,[[c.xlabel,'point','break_before',...(c.coords?['a','b','c']:[]),...c.series.map(s=>s.name+' / '+c.ylabel)],
    ...c.x.map((x,i)=>[x,i+1,c.breaks?.includes(i)?1:0,...(c.coords?.[i]||[]),...c.series.map(s=>s.y[i])])])
  const {width,height}=p
  const svg=annotatedSVG(c,p,meta)
  if(type==='SVG')download(name+'.svg',svg,'image/svg+xml')
  else await saveSvgPng(name,svg,width,Number(svg.match(/height="(\d+)"/)[1]))
}

function modePlot(m,idx){
  const raw=m.kind!=='插值 flvec',cut=new Set(m.breaks)
  const x=m.points.map((p,i)=>raw?p.index:i+1)
  if(!raw && m.points.every(p=>p.cart)){
    x[0]=0
    for(let i=1;i<x.length;i++)x[i]=x[i-1]+(cut.has(i)?0:Math.hypot(...m.points[i].cart.map((a,k)=>a-m.points[i-1].cart[k])))
    if(x.at(-1)===0)x.splice(0,x.length,...m.points.map((p,i)=>i+1))
  }
  return {x,kind:'phonon',title:m.kind+' · '+m.name,modeIndex:idx,task:m.task,run:m.run,
    series:m.points[0].modes.map((s,j)=>({name:'模式 '+(j+1),scatter:raw,size:3.5,y:m.points.map(p=>p.modes[j].f)})),
    ticks:m.ticks,breaks:m.breaks,coords:m.points.map(p=>p.q),refs:m.refs||m.points.map(p=>p.source),
    xlabel:raw?'原始不可约 q 点序号':m.points.every(p=>p.cart)&&x[0]===0?'路径距离 (2π/a)':'路径点序号',ylabel:'频率 (THz)',
    note:raw?'离散网格按原始文件号排列，点之间没有路径含义。点击频率点查看本次位移。':'同一 flvec 的路径与位移。选中曲线采样点打开振型。'}
}
const figures=()=>[...DB.charts,...DB.modes.map((m,i)=>m.copyOf==null||!scope(DB.modes[m.copyOf])?modePlot(m,i):null)]
const picked=list=>list.flatMap((v,n)=>v&&analysisScope(v)?[[n,(v.demo?'演示 · ':v.task?nameOf(v.task)+' / ':'')+v.title]]:[])
function showEdges(c){
  if(!c.edges)return ''
  const e=c.edges,edge=k=>{
    const v=e[k]
    const i=v.points[0],tick=c.ticks.find(row=>row[0]===i)
    return metric(k+' · '+fmt(v.energy,6)+' eV',tick?.[1]||'#'+(i+1),'带 '+v.bands.join(', ')+' · ('+c.coords[i].map(t=>fmt(t,4)).join(', ')+')','pin')
  }
  return metrics(metric('路径带隙',fmt(e.gap,6)+' eV','E(CBM) − E(VBM)','wave'),
    metric('最小直接带隙',fmt(e.direct,6)+' eV','同一 k 点','chart'),edge('VBM'),edge('CBM'))
}
const field=(id,label,value='',extra='')=>'<label class="control"><span>'+esc(label)+'</span><input id="'+id+'" value="'+esc(value)+'" '+extra+'></label>'
views.charts=()=>{
  const list=figures(),choices=picked(list)
  if(!choices.length){
    $('#content').innerHTML=header('科研图谱','自动读取带边、声子、DOS 与热导数据',toggleDemo())+importEmpty('当前没有匹配的图表');return
  }
  if(!choices.some(([i])=>i===state.chart)){state.chart=choices[0][0];state.plotRange=undefined;state.focus=null}
  const c=list[state.chart]
  const y=state.plotRange||c.window||autoDomain(c.series.flatMap(s=>s.y))
  const bar=flow(select('figure-select',choices,state.chart,'数据集','grow'),
    select('series-select',[['','全部'],...c.series.map((s,i)=>[i,s.name])],state.focus??'','高亮序列'),
    field('minY','纵轴下限',fmt(y[0],8),'type="number" step="any"'),field('maxY','纵轴上限',fmt(y[1],8),'type="number" step="any"'),
    btn('应用','range','','secondary'),btn('全范围','fullPlot'))
  $('#content').innerHTML=header('科研图谱','悬停读取数值，点击固定采样点。图表保留原始点序、符号和断点。',flow(toggleDemo(),btn('收敛曲线','go','scans','','wave')))+demoNotice()+
    '<div class="toolbar">'+bar+'</div>'+showEdges(c)+panel(c.title,'<div id="main-plot"></div><div id="pin-note" class="note">'+esc(c.note||'点击图内采样点定位原始记录。')+'</div>'+
      '<div class="detail-row">'+tag(c.x.length+' 个点')+tag(c.series.length+' 个序列')+
      (c.reference?tag(c.reference+' 零点 '+fmt(c.zero,7)+' eV'):'')+(c.kind==='phonon'?tag('负频率标红','bad'):'')+
      (c.breaks?.length?tag('分段 '+(c.breaks.length+1)):'')+'</div>'+lineage(c),chartTools('main-plot'))
  bind('figure-select','change',id=>actions.figure(id))
  bind('series-select','change',v=>{state.focus=v===''?null:Number(v);render()})
  mountPlot('main-plot',c,{yRange:y,focus:state.focus,onSelect(i,j){
    if(c.modeIndex!=null){actions.toMode([c.modeIndex,i,j].join('|'));return}
    const coords=c.coords?.[i]
    $('#pin-note').innerHTML=tag('#'+(i+1))+' '+esc(c.series[j].name)+'　'+fmt(c.series[j].y[i],9)+'　'+esc(c.ylabel)+
      (coords?'　('+coords.map(a=>fmt(a,7)).join(', ')+')':'　x = '+fmt(c.x[i],9))+
      (c.kind==='phonon'?'<br>此处只有插值频率。载入同批 flvec 后，可在它自己的色散图上选择振型。':'')
  }})
}
Object.assign(actions,{
  figure(id){state.chart=+id;state.demo=!!DB.charts[+id]?.demo;state.plotRange=null;state.focus=null;go('charts')},
  range(){
    const lo=Physics.number($('#minY').value),hi=Physics.number($('#maxY').value)
    if(lo>=hi||!Number.isFinite(hi-lo))throw Error('下限需要小于上限')
    state.plotRange=[lo,hi];render()
  },
  fullPlot(){const c=figures()[state.chart];state.plotRange=autoDomain(c.series.flatMap(s=>s.y));state.focus=null;render()}
})
