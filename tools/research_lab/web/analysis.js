const analysisScope=x=>scope(x)&&!!x.demo===state.demo
const toggleDemo=()=>state.batches.some(b=>b.demo)?tabbar('demoView',[['real','已读取'],['demo','演示']],state.demo?'demo':'real'):''
const demoNotice=()=>state.demo?tip('当前是虚构演示数据，与真实计算分开。',true):''
actions.demoView=v=>{
  state.demo=v==='demo';state.scan=state.chart=state.activeBatch=state.scanKey=state.plotRange=state.fitIndex=undefined
  state.trFilter={};state.trTab='values';render()
}
const inputNum=(value,unit)=>Number.isFinite(value)?fmt(value,6)+(unit==='1'?'':' '+unit):'—'
const statusTag=st=>st==null?tag('待核对','warn'):st?tag('达到阈值','good'):tag('未达到','bad')
function scanSets(s,k){
  const [name,unit]=s.metrics[k]
  return DB.scans.filter(x=>analysisScope(x)&&x.task===s.task&&x.metrics[k]?.[0]===name&&x.metrics[k]?.[1]===unit&&
    x.scan===s.scan&&x.groupKey===s.groupKey)
}
function compareBasis(s,base){
  const a=s.points.find(p=>!p.joint)?.params||{},b=base.points.find(p=>!p.joint)?.params||{}
  const mask=[s.axis,base.axis]
  return s.condition===base.condition&&Object.keys({...a,...b}).every(k=>mask.includes(k)||JSON.stringify(a[k])===JSON.stringify(b[k]))
}
function scanPanel(s,k,tol,form){
  const [title,unit]=s.metrics[k],res=Physics.assess(s,k,tol,form)
  const simple=res.rows.filter(r=>!r.p.joint)
  const final=simple.at(-1),u=form==='abs'?unit:'%'
  const sets=scanSets(s,k),siblings=sets.filter(x=>x.axis===s.axis&&(!s.scan?x===s:true))
  const checks=siblings.map(x=>({s:x,...Physics.assess(x,k,tol,form)}))
  const done=checks.filter(check=>check.stable===true).length
  const ncomp=Math.max(1,...simple.map(r=>Array.isArray(r.p.values[k])?r.p.values[k].length:1))
  const c={task:s.task,run:s.run,refs:uniq(simple.flatMap(r=>r.p.refs)),title:s.name+' · '+title,demo:!!s.demo,
    evidence:s.points.map(p=>({id:p.id,params:p.params,source:p.run,notes:p.why})),file:s.file,
    kind:'scan',xlabel:s.xlabel,ylabel:title+' ('+unit+')',x:simple.map(r=>r.p.x),
    series:Array.from({length:ncomp},(_,i)=>({name:ncomp===1?title:'分量 '+(i+1),dots:true,
      y:simple.map(r=>r.reason?null:Array.isArray(r.p.values[k])?r.p.values[k][i]:r.v)})),
    note:'单因素可比段。'+(s.scope||'')+(tol?' 容差 '+tol+' '+u:' 未指定容差。')}
  const extra=checks.length>1?panel('温度与载流子覆盖',table(['表内工况','档位','末档变化','三档首尾差','结论'],
    checks.map(x=>[btn(x.s.condition||x.s.name,'pickScan',DB.scans.indexOf(x.s),'link'),x.rows.length,inputNum(x.rows.at(-1)?.d?.[form],u),
      inputNum(x.drift?.[form],u),statusTag(x.stable)]))+tip('只比较同一物性和单位。未列出的工况无法推断。任一列缺档、失败或固定条件改变时，整组不予通过。')):''
  const impacts=sets.filter(t=>compareBasis(t,s)).map(t=>{
    const a=Physics.assess(t,k,tol,form)
    const changes=a.rows.filter(x=>!x.reason&&!x.p.joint&&Number.isFinite(x.d?.[form]))
    const max=changes.reduce((best,x)=>!best||x.d[form]>best.d[form]?x:best,null)
    return {t,max,valid:!a.flags.filter(z=>z!=='尚未指定容差').length}
  }).filter(v=>v.max&&v.valid).sort((a,b)=>b.max.d[form]-a.max.d[form])
  const ranking=impacts.length>1?panel('各扫描的最大相邻变化',
    table(['参数','对应档位','最大变化','已测区间'],impacts.map(({t,max})=>[btn(t.xlabel,'pickScan',DB.scans.indexOf(t),'link'),fmt(max.p.x),
      inputNum(max.d[form],u),t.points.filter(p=>!p.joint).map(p=>fmt(p.x)).join(' → ')]))+
    tip('按当前测试范围排序。不同扫描跨度会改变排名，不代表独立因果效应。')):''
  const message=res.flags.length?res.flags.join('。')+'。':res.stable?(done===checks.length?
    '末三档相邻变化和首尾差均满足所填容差，可考虑停止加密，仍需人工核对其他物性。':'本组满足阈值，其他工况仍有待核项。'):
    '当前档位仍有明显漂移。建议先核对较敏感的条件，再决定是否补档。'
  const confounded=res.rows.filter(r=>r.reason&&r.p.joint).length
  const lastChange=final?.reason?null:final?.d
  $('#scan-details').innerHTML=metrics(metric('末档绝对变化',fmt(lastChange?.abs,6),unit,'diff'),
    metric('相对上一档',lastChange&&lastChange.percent!=null?fmt(lastChange.percent,5)+'%':'—','分母取上一档绝对值','chart'),
    metric('末三档首尾差',res.flags.some(x=>x.includes('不可比'))?'—':fmt(res.drift?.[form]),u,'wave'),
    metric('已达标工况',done+' / '+checks.length,'单独列出 '+confounded+' 项联合对照','check'))+
    panel(title,'<div id="scan-plot"></div>'+tip(message,res.stable!==true||done<checks.length)+
      '<p class="note">'+esc(s.scope)+' '+(ncomp>1?'差值取逐分量之差的最大绝对值。表格数值为绝对值最大的分量。':'')+'</p>',flow(statusTag(res.stable),chartTools('scan-plot')))+
    panel('逐档核对',table(['档位',title,'相邻差值','相对变化','核时','检查','记录与依据'],res.rows.map((r,i)=>{
      const p=r.p
      return [btn(fmt(p.x),'scanPoint',i,'link')+(p.reuse?tag('复用'):''),fmt(r.v,9),fmt(r.d?.signed,6),r.d?.percent!=null?fmt(r.d.percent)+'%':'—',fmt(p.cost),
        r.reason?tag(short(r.reason,52),'warn'):s.partial?muted('仅诊断'):r.pass==null?muted('基准或未设阈值'):statusTag(r.pass),
        btn(short(p.id,36),'scanPoint',i,'link')]
    })),btn('导出逐档表','scanExport','','tiny','down'))+extra+ranking+
    '<div class="note">判据同时检查最后两个相邻差和末三档首尾漂移。百分比使用上一档最大绝对分量作分母，零分母留空。结果不触发停算或提交。</div>'
  if(simple.some(r=>!r.reason))mountPlot('scan-plot',c,{height:330,onSelect:(i)=>actions.scanPoint(res.rows.indexOf(simple[i]))})
  else $('#scan-plot').innerHTML=empty('暂无可连线的档位','核对下表中的输入、来源和状态。')
  actions.scanPoint=v=>{
    const r=res.rows[+v],p=r.p
    show('档位 '+fmt(p.x)+' · '+short(p.id,55),lineage({task:s.task,run:p.run,refs:p.refs})+(r.reason?tip(r.reason,true):'')+
      '<p class="mono">'+esc(JSON.stringify(p.values[k]??null))+'</p>'+
      table(['固定项与自变量','原值'],Object.entries(p.params).map(([key,value])=>[esc(key),esc(value)])))
  }
  actions.scanExport=()=>exportCSV((s.demo?'演示-':'')+'收敛-'+title,[[s.xlabel,title+' '+unit,'相邻差','变化 %','三档判据','标记','来源','记录','核时'],
    ...res.rows.map(r=>[r.p.x,r.v,r.d?.signed,r.d?.percent,res.stable==null?'待核对':res.stable,r.reason,r.p.id,r.p.run,r.p.cost])])
}
actions.pickScan=id=>{state.scan=+id;render()}
views.scans=()=>{
  const items=DB.scans.flatMap((s,i)=>analysisScope(s)?[[i,(s.task?nameOf(s.task)+' / ':'')+s.name]]:[])
  const heading=header('收敛分析','逐档检查物性变化、联动参数与工况覆盖。阈值由你设定。',toggleDemo())+demoNotice()
  if(!items.length){$('#content').innerHTML=heading+importEmpty('没有匹配的扫描数据');return}
  if(!items.some(([i])=>i===state.scan))state.scan=items.find(([i])=>!DB.scans[i].partial)?.[0]??items[0][0]
  const s=DB.scans[state.scan],choices=Object.entries(s.metrics).map(([k,[title,unit]])=>[k,title+' ('+unit+')'])
  if(!choices.some(([k])=>k===state.scanKey))state.scanKey=choices[0][0]
  const k=state.scanKey,form=state.scanForm||'abs'
  const key=JSON.stringify([!!s.demo,s.task,s.scan,k,s.metrics[k],form])
  state.tolerances??=new Map()
  const tol=state.tolerances.get(key)
  $('#content').innerHTML=heading+'<div class="toolbar">'+flow(
    select('scan-list',items,state.scan,'扫描与工况','grow'),select('scan-key',choices,k,'物性'),
    select('tol-type',[['abs','绝对差'],['percent','相对变化 %']],form,'判据'),
    field('tol','容差',tol??'','type="number" min="0" step="any" placeholder="未指定"'),
    btn('评估','assess','','primary','check'))+'</div><div id="scan-details"></div>'
  bind('scan-list','change',actions.pickScan);bind('scan-key','change',v=>{state.scanKey=v;render()})
  bind('tol-type','change',v=>{state.scanForm=v;render()})
  actions.assess=()=>{
    const val=$('#tol').value
    if(!val){state.tolerances.delete(key);render();return}
    const n=Physics.number(val)
    if(n<=0)throw Error('容差须大于零')
    state.tolerances.set(key,n);render()
  }
  bind('tol','keydown',(v,e)=>{if(e.key==='Enter')actions.assess()})
  scanPanel(s,k,tol,form)
}

const trKeys=['batch','case','task','run','file','material','model','carrier','direction','basis','T','n','method','scatter','tau_kind','kl_method','point']
const sameGroup=(rows,except)=>Physics.group(rows,r=>JSON.stringify(trKeys.filter(k=>!except.includes(k)).map(k=>r[k])))
const asClass=r=>[r.material,r.case,r.method,r.carrier,r.direction].filter(Boolean).join(' / ')
const trDesc=r=>asClass(r)+' · '+(r.T||'—')+' K · '+(r.n?tickLabel(r.n):'—')+' cm⁻³'
const mName=k=>Physics.metrics[k].join(' · ')
const goodData=r=>!r.reasons.length
const readout=(r,k)=>inputNum(r.values[k],Physics.metrics[k][1])
function pointDetail(i){
  const r=state.tables[+i]
  show('数据行 '+r.row+' · '+short(r.file,50),
    '<h3>'+esc(trDesc(r))+'</h3>'+lineage(r)+
    (r.reasons.length?tip(r.reasons.join('。'),true):tip('表内口径通过初筛，仍需核对原始证据、张量适用条件和计算方法。'))+
    table(['属性','读数'],Object.entries(r.values).map(([k,v])=>[esc(Physics.metrics[k][0]),esc(readout(r,k))]))+
    table(['条件','记录'],[['结构与模型',esc(r.model)],['坐标基准',esc(r.basis)],['温度 K',fmt(r.T)],['浓度 cm⁻³',fmt(r.n)],
      ['散射项',esc(r.scatter)],['τ 定义',esc(r.tau_kind)],['κL 方法',esc(r.kl_method)],['求解状态',esc(r.status)],
      ['逐态标识',esc(r.point)],['运行 / 求解 / 块 / 迭代 / 来源行',esc(r.solve)],['依据',esc(r.source)]]))
}
const rowLink=(r,label)=>btn(label||short(asClass(r),35)||'条目 '+r.row,'transportPoint',state.tables.indexOf(r),'link')
function exportTransport(rows){
  const fields=Object.keys(Physics.metrics)
  exportCSV((state.demo?'演示-':'')+'输运诊断',[[...trKeys,'status','evidence','warnings',...fields.map(mName)],
    ...rows.map(r=>[...trKeys.map(k=>r[k]),r.status,r.source,r.reasons.join('；'),...fields.map(k=>r.values[k])])])
}
function trControls(data){
  state.trFilter??={}
  const fields=[['batch','数据表'],['material','材料'],['method','方法'],['carrier','通道'],['direction','方向'],['T','温度 K'],['n','浓度 cm⁻³']]
  const sets=fields.map(([k,name])=>{
    const vals=uniq(data.map(r=>r[k]).filter(x=>x!=null&&x!==''))
    if(!vals.some(v=>String(v)===state.trFilter[k]))state.trFilter[k]=''
    if(typeof vals[0]==='number')vals.sort((a,b)=>a-b)
    return select('tr-'+k,[['','全部'],...vals.map(v=>[v,k==='batch'?'#'+v+' '+data.find(r=>r.batch===v).file:k==='n'?tickLabel(v):v])],state.trFilter[k],name,k==='batch'?'grow':'')
  })
  const rows=data.filter(r=>fields.every(([k])=>!state.trFilter[k]||String(r[k])===state.trFilter[k]))
  const control='<div class="toolbar">'+flow(...sets,btn('清空筛选','trReset','','','reset'))+'</div>'
  return {rows,control,bindAll(){
    for(const [k] of fields)bind('tr-'+k,'change',v=>{state.trFilter[k]=v;state.trPage=0;state.trA=state.trB=undefined;render()})
  }}
}
function trValues(rows,root){
  const metrics=Object.keys(Physics.metrics).filter(k=>rows.some(r=>Number.isFinite(r.values[k])))
  if(!metrics.includes(state.trMetric))state.trMetric=metrics.includes('zt')?'zt':metrics.includes('mu')?'mu':metrics[0]
  const key=state.trMetric,x=state.trAxis||'T'
  const valid=rows.filter(r=>goodData(r)&&Number.isFinite(r.values[key]))
  const groups=[...sameGroup(valid,[x]).values()].map(group=>[...group].sort((a,b)=>a[x]-b[x]))
  const i=groups[state.trGroup]?state.trGroup:0,group=groups[i]||[]
  const label=r=>[asClass(r),x==='T'?tickLabel(r.n)+' cm⁻³':r.T+' K',r.scatter,r.point,'#'+r.batch].filter(Boolean).join(' · ')
  const tool=flow(select('tr-metric',metrics.map(k=>[k,mName(k)]),key,'指标'),
    select('tr-axis',[['T','温度 K'],['n','log₁₀ 浓度 cm⁻³']],x,'横轴'),
    groups.length?select('tr-group',groups.map((g,j)=>[j,label(g[0])]),i,'固定工况','grow'):'')
  const excluded=rows.filter(r=>r.reasons.length)
  const page=Math.min(state.trPage||0,Math.floor((rows.length-1)/40)),start=page*40
  const next=flow(btn('上页','trPage',Math.max(page-1,0),'tiny'),muted((start+1)+'–'+Math.min(start+40,rows.length)+' / '+rows.length),btn('下页','trPage',page+1,'tiny'))
  const fixed=['S','sigma','PF','mu','tau','ke','kl','total','zt']
  const cols=uniq([key,...fixed,...metrics]).filter(k=>metrics.includes(k))
  root.innerHTML=panel('输运趋势',tool+(group.length?'<div id="tr-plot"></div>'+lineage(group[0]):tip('当前指标缺少已核对的同工况读数。可在下表查看原始量与原因。',true))+
    '<p class="note">按同一文件、序列、材料、模型、方法、散射与坐标基准分组。输入时应保持方向和温度一致，单点只画散点。</p>',group.length?chartTools('tr-plot'):'')+
    panel('数据与计算结果',flow(tag('表内通过 '+(rows.length-excluded.length),'good'),tag('仅诊断 '+excluded.length,excluded.length?'warn':''),
      btn('导出筛选结果','trExport','','tiny','down'))+
      table(['方法 / 方向','T (K)','n (cm⁻³)',...cols.map(mName),'条件与证据'],rows.slice(start,start+40).map(r=>[
        rowLink(r),fmt(r.T),r.n?tickLabel(r.n):'—',...cols.map(k=>fmt(r.values[k],6)),
        r.reasons.length?rowLink(r,'待核 · '+short(r.reasons[0],32)):tag('表内通过','good')]),'wide-table'),next)+
    tip('按标量或可独立处理的对角分量计算。PF = S²σ，开路 κe = 闭路 κe − PF × T，ZT = PF × T / (κe + κL)。功率因子显示为 mW/(m·K²)，计算用 W/(m·K²)。不从逐态寿命直接推输运 τ。')
  if(group.length){
    const r=group[0],c={task:r.task,run:r.run,file:r.file,demo:r.demo,refs:r.refs,kind:'transport',title:Physics.metrics[key][0]+' · '+label(r),
      series:[{name:Physics.metrics[key][0],dots:true,y:group.map(a=>a.values[key])}],x:group.map(a=>x==='T'?a.T:Math.log10(a.n)),
      xlabel:x==='T'?'温度 (K)':'log₁₀(n / cm⁻³)',ylabel:mName(key),evidence:group.map(a=>({row:a.row,source:a.source,model:a.model,T:a.T,n:a.n}))}
    mountPlot('tr-plot',c,{height:310,noLegend:true,onSelect:n=>pointDetail(state.tables.indexOf(group[n]))})
  }
  bind('tr-metric','change',v=>{state.trMetric=v;state.trGroup=0;render()})
  bind('tr-axis','change',v=>{state.trAxis=v;state.trGroup=0;render()})
  bind('tr-group','change',v=>{state.trGroup=+v;render()})
}
function trOptima(rows,root){
  const picks=Physics.optima(rows)
  const maxima=picks.length?panel('各序列的最高采样 ZT',table(['分组','温度 K','浓度 cm⁻³','ZT','样本数','覆盖范围'],
    picks.map(({best:r,count,tBoundary,nBoundary})=>[rowLink(r),fmt(r.T),tickLabel(r.n),fmt(r.values.zt),count,
      tBoundary||nBoundary?tag([tBoundary?'温度':'',nBoundary?'浓度':''].filter(Boolean).join('、')+'触边或不足','warn'):tag('内点','good')]))+
      tip('仅比较筛选后的离散样本，未外推。边界检查在相同浓度下看温度、相同温度下看浓度。请核对缺档。')):tip('无可比的 ZT。请提供相同工况下的 S、σ、开路 κe 和 CONV κL。',true)
  const data=rows.filter(goodData)
  const directions=[]
  for(const g of sameGroup(data,['direction']).values()){
    const r=g[0]
    if(!['xx','yy','zz'].every(k=>g.some(x=>x.direction===k)))continue
    for(const k of ['mu','sigma','PF','kl','ke','zt']){
      const y=['xx','yy','zz'].map(axis=>g.find(x=>x.direction===axis).values[k])
      if(!y.every(x=>x>0))continue
      directions.push([rowLink(r,[r.case,r.method,r.T+' K',tickLabel(r.n),r.carrier].join(' · ')),esc(mName(k)),...y.map(x=>fmt(x)),fmt(Math.max(...y)/Math.min(...y))])
    }
  }
  root.innerHTML=maxima+panel('各向异性',directions.length?table(['工况','指标','xx','yy','zz','最大 / 最小'],directions):
    tip('需提供同一模型、坐标基准、序列和工况下的 xx、yy、zz 正值。平均值与对角化主值不参与。'))
}
function trCompare(rows,root){
  const choices=rows.map((r,i)=>[i,'#'+r.batch+'/'+r.row+' '+trDesc(r)])
  const a=rows[state.trA]||rows.find(r=>goodData(r)&&Number.isFinite(r.values.mu))||rows[0]
  const b=rows[state.trB]||rows.find(r=>r.method!==a.method&&goodData(r)&&!Physics.mismatches(a,r,[...Physics.conditions,'basis']).length)||rows.find(r=>r!==a)||a
  const diff=Physics.mismatches(a,b,[...Physics.conditions,'basis'])
  if(a===b)diff.push('两侧相同记录')
  if(!goodData(a)||!goodData(b))diff.push('数据状态或来源待查')
  const fields=Object.keys(Physics.metrics).filter(k=>Number.isFinite(a.values[k])||Number.isFinite(b.values[k]))
  const compare=fields.map(k=>{
    const why=[...diff]
    if(['tau','sigma_tau'].includes(k)||(['sigma','PF','ke','closed','total','zt'].includes(k)&&(a.tau_kind||b.tau_kind)))
      why.push(...Physics.mismatches(a,b,['tau_kind']))
    if(['rate','lifetime'].includes(k))why.push(...Physics.mismatches(a,b,['point']))
    if(['kl','total','zt'].includes(k))why.push(...Physics.mismatches(a,b,['kl_method']))
    const d=why.length?null:Physics.delta(b.values[k],a.values[k])
    return [esc(mName(k)),fmt(a.values[k]),fmt(b.values[k]),fmt(d?.signed),d?.percent!=null?fmt(d.percent)+'%':'—',
      why.length?tag(short(why.join('、'),42),'warn'):d?tag('同工况','good'):tag('缺对应量')]
  })
  root.innerHTML=panel('方法与工况对照',flow(select('tr-a',choices,rows.indexOf(a),'基准 A','grow'),select('tr-b',choices,rows.indexOf(b),'对照 B','grow'))+
    table(['计算条件','A','B'],[['方法','method'],['结构与模型','model'],['散射','scatter'],['坐标','basis'],['τ 定义','tau_kind'],['κL 来源','kl_method'],['逐态标识','point']].map(([s,k])=>[s,esc(a[k]||'—'),esc(b[k]||'—')]))+
    flow(rowLink(a,'查看 A 的来源'),rowLink(b,'查看 B 的来源'))+
    (diff.length?tip('暂停计算差值。'+diff.join('、'),true):tip('只作同工况的数值对照。方法、散射范围或 τ 定义不同时，需结合各自假设解释。'))+
    table(['指标','A','B','B − A','相对变化','口径'],compare))
  bind('tr-a','change',v=>{state.trA=+v;render()})
  bind('tr-b','change',v=>{state.trB=+v;render()})
}
function trScatter(rows,root){
  const valid=rows.filter(r=>goodData(r)&&r.point&&r.scatter&&Number.isFinite(r.values.rate))
  const list=[]
  for(const data of sameGroup(valid,['scatter']).values()){
    for(const r of data)list.push([rowLink(r),fmt(r.T),esc(r.point),esc(r.scatter),fmt(r.values.rate,7),fmt(r.values.lifetime),esc(r.source)])
  }
  root.innerHTML=panel('逐态散射与寿命',list.length?table(['工况','T (K)','状态','机制','散射率 (s⁻¹)','倒数 (fs)','依据'],list):tip('缺少已核对的逐态数据。下载散射分解模板，提供 state_id、机制和 s⁻¹ 单位的散射率。'))+
    tip('只对显式给定的逐态散射率取倒数。未把不同机制自动相加，未把谱线展宽当作散射率，未与迁移率反推的 τ 混用。')
}

function trFits(root){
  const data=state.fits.filter(analysisScope)
  if(!data.length){root.innerHTML=importEmpty('暂无应变或有效质量数据');return}
  const item=data[state.fitIndex]||data[0]
  root.innerHTML=panel('拟合结果',select('fit-choice',data.map((f,i)=>[i,f.name+' · '+f.plots[0].title]),data.indexOf(item),'拟合序列')+
    metrics(...Object.entries(item.outputs).map(([k,v])=>metric(k,fmt(v,7),'模型下的估计值','chart')))+lineage(item)+tip(item.notes.join(' ')))+
    item.plots.map((p,i)=>panel(p.title,flow(tag('R² '+fmt(p.fit.r2,7)),tag('RMSE '+fmt(p.fit.rmse,6)+' eV'),tag('升幂系数 '+p.fit.coeff.map(v=>fmt(v,7)).join(', ')))+
      '<div id="fit-'+i+'"></div>'+table([p.xlabel,p.ylabel,'拟合值 (eV)','残差 (eV)','出处'],p.x.map((x,j)=>[fmt(x),fmt(p.y[j],9),fmt(p.fit.fitted[j],9),fmt(p.y[j]-p.fit.fitted[j]),esc(item.evidence[j])])),chartTools('fit-'+i))).join('')
  for(const [i,p] of item.plots.entries()){
    const c={...item,kind:'fit',title:p.title+' · '+item.name,x:p.x,xlabel:p.xlabel,ylabel:p.ylabel,
      series:[{name:'实测',scatter:true,size:5,y:p.y},{name:'拟合采样',dash:true,y:p.fit.fitted}]}
    mountPlot('fit-'+i,c,{height:290})
  }
  bind('fit-choice','change',v=>{state.fitIndex=+v;render()})
}
function trValleys(root){
  const data=state.valleys.filter(analysisScope)
  if(!data.length){root.innerHTML=importEmpty('尚未导入不等价能谷与重数');return}
  root.innerHTML=panel('能谷简并度',flow(field('valley-window','带边能窗 (meV)',state.valleyTol??'','type="number" min="0" step="any" placeholder="需指定"'),btn('统计','valleys','','primary'))+
    tip('仅对已去重的不等价谷按输入的对称重数计数，不含自旋。n 取最低能量，p 取最高能量。高对称路径重复出现的带边点不能证明全区简并度。'))+
    data.map(s=>panel(s.name,table(['能谷','倒格分数坐标','能量 eV','距带边 meV','重数','计入','证据'],s.entries.map(r=>[
      esc(r.id),esc(vectorText(r.k)),fmt(r.energy,8),fmt(r.delta,7),r.g,state.valleyTol==null?'—':r.delta<=state.valleyTol+1e-9?tag('是','good'):'否',esc(r.source)]))+lineage(s),
      tag(state.valleyTol==null?'待设能窗':'总重数 '+s.entries.reduce((v,r)=>v+(r.delta<=state.valleyTol+1e-9?r.g:0),0)))).join('')
}
Object.assign(actions,{
  trPage(id){state.trPage=+id;render()},trExport(){exportTransport(state.filteredRows)},
  trReset(){state.trFilter={};state.trA=state.trB=state.trGroup=state.trPage=undefined;render()},
  transportPoint:pointDetail,trTab(k){state.trTab=k;render()},
  valleys(){const n=Physics.number($('#valley-window').value);if(n<0)throw Error('能窗应为非负');state.valleyTol=n;render()}
})
views.transport=()=>{
  const data=state.tables.filter(analysisScope)
  state.trTab??=data.length?'values':state.fits.some(analysisScope)?'fits':state.valleys.some(analysisScope)?'valleys':'values'
  const kind=state.trTab
  const heading=header('输运分析','对齐温度、方向、浓度、散射范围与弛豫时间定义，保留原表和核算值。',toggleDemo())+demoNotice()
  const tabs=tabbar('trTab',[['values','物性与 ZT'],['opt','最优点与各向异性'],['compare','方法对照'],['scatter','散射机制'],['fits','质量与形变势'],['valleys','能谷简并']],kind)
  const {control,rows,bindAll}=trControls(data)
  state.filteredRows=rows
  $('#content').innerHTML=heading+'<div class="subnav">'+tabs+'</div>'+(!['fits','valleys'].includes(kind)&&data.length?control:'')+'<div id="tr-content"></div>'
  const root=$('#tr-content')
  if(kind==='fits')return trFits(root)
  if(kind==='valleys')return trValleys(root)
  bindAll()
  if(!data.length){
    root.innerHTML=importEmpty('尚未导入输运结果')+panel('支持的结果',table(['类型','可读取内容','标准表'],[
      ['DP 与 EPW','迁移率、τ、SERTA / IBTE 末轮与历史块',btn('输运模板','template','transport','link')],
      ['BoltzTraP','Seebeck、σ/τ、σ、功率因子、开闭路 κe',btn('输运模板','template','transport','link')],
      ['ShengBTE','CONV / RTA 和累积曲线见科研图谱。合成 ZT 需核对 CONV 来源。',btn('科研图谱','go','charts','link')],
      ['拟合与能谷','局部能带曲率、应变与形变势、等价谷重数',flow(btn('质量','template','mass','link'),btn('应变','template','strain','link'),btn('能谷','template','valleys','link'))]
    ]));return
  }
  if(!rows.length){root.innerHTML=empty('没有匹配的工况','请检查筛选条件。',btn('清空筛选','trReset'));return}
  ;({values:trValues,opt:trOptima,compare:trCompare,scatter:trScatter})[kind](rows,root)
}
