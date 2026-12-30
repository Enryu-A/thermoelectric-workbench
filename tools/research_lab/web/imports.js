/* Imported tables live in this browser tab. No persistence, server, or automatic upload. */
const examples={
 transport:['输运与 ZT','material,model,series,T_K,carrier,direction,basis,n_cm3,method,scattering,tau_kind,kL_method,S_uVK,sigma_Sm,sigma_over_tau,tau_fs,mu_cm2Vs,ke_open_WmK,ke_closed_WmK,kL_WmK,status,evidence,join_id'],
 scans:['参数收敛','scan,axis,level,planned,metric,unit,value,T_K,carrier,method,n_cm3,direction,model,nk1,nq1,degaussw_eV,fsthick_eV,status,evidence,cost_core_h'],
 strain:['应变与形变势','material,model,series,direction,carrier,T_K,strain,edge_eV,total_eV,volume_A3,mstar_m0,status,evidence'],
 mass:['有效质量','material,model,series,direction,carrier,band,k_invA,energy_eV,status,evidence'],
 valleys:['能谷简并','material,model,series,carrier,valley,k1,k2,k3,energy_eV,multiplicity,status,evidence'],
 mechanisms:['散射分解','material,model,series,T_K,carrier,direction,basis,n_cm3,method,state_id,scattering,rate_s_inv,status,evidence'],
 plot:['自定义曲线','plot,x_label,x_unit,x,series,y_label,y_unit,y,break_before,tick,evidence']
}
Object.assign(state,{valleys:[],batches:[],scanInput:[],batchNo:0})
function sample(name){
  const rows=[],add=values=>rows.push(values)
  if(name==='transport'){
    for(const t of [300,500,700])for(const n of ['1e18','1e19','1e20']){
      const m=Number(n)/1e19,d=Math.log10(m),a=(t-500)/200
      for(const axis of ['xx','yy','zz']){
        const k=axis==='xx'?1:axis==='yy'?.93:1.09
        add(['示例晶体','m1','A',t,'n',axis,'cart',n,'EPW-IBTE','e-ph','transport','CONV',
          -200+30*d,1e5*k*(1+.24*d)/(1+.2*a*a+.35*d*d),'',12,142*k,.8+.5*d+.4*a, '',1.2,'ok','demo-'+t+axis+n,''])
      }
      for(const method of ['DP','EPW-SERTA'])add(['示例晶体','m1','A',t,'n','xx','cart',n,method,method==='DP'?'acoustic':'e-ph','transport','','','','','',method==='DP'?198:116,'','','','ok','demo-'+method+t+n,''])
    }
  }else if(name==='scans'){
    for(const t of [300,600])for(const ch of ['n','p'])for(const [i,x] of [12,18,24,30].entries()){
      const base=(ch==='n'?180:220)*300/t
      add(['演示网格','nkf',x,'12|18|24|30','mu','cm²/(V·s)',base*[.92,.993,.998,1][i],t,ch,'IBTE','1e19','xx','m1',6,3,.01,.3,'ok','demo-'+t+ch+x,[100,260,550,1030][i]])
    }
  }else if(name==='strain'||name==='mass'){
    for(const i of [-2,-1,0,1,2]){
      const x=.005*i
      add(['示例晶体','m1','A','xx','n',...(name==='mass'?[7,2*x,1.05+7.61996*(2*x)**2]:[300,x,1.05+4.8*x, -40+52*x*x,200,.5]),'ok','demo-'+i])
    }
  }else if(name==='valleys'){
    add(['示例晶体','m1','A','n','Γ',0,0,0,1.05,1,'ok','demo-G'])
    add(['示例晶体','m1','A','n','X',0,.5,0,1.069,3,'ok','demo-X'])
  }else if(name==='mechanisms'){
    for(const mech of ['acoustic','optical'])for(const T of [300,500,700])
      add(['示例晶体','m1','A',T,'n','xx','cart','1e19','EPW','k1-band7',mech,1e13*T/300*(mech==='acoustic'?1:3),'ok','demo-'+mech+T])
  }else for(let i=-20;i<=20;i++)add(['演示 DOS','E − Fermi','eV',i*.1,'total','DOS','states/eV',Math.sin(i/5)**2,0,'','demo'])
  return [examples[name][1].split(','),...rows]
}
function valleySets(rows,file){
  const cols=['material','model','series','carrier']
  return [...Physics.group(rows,r=>JSON.stringify(cols.map(k=>r[k]))).values()].map(data=>{
    const first=data[0],type=first.carrier
    if(!cols.every(k=>first[k])||!['n','p'].includes(type))throw Error('能谷需要材料、模型、序列、n/p 通道')
    const ids=new Set(),points=new Set()
    const entries=data.map(r=>{
      const g=Physics.number(r.multiplicity),k=[r.k1,r.k2,r.k3].map(x=>Physics.number(x))
      const code=k.map(x=>Math.round(x*1e7)%1e7).map(x=>x<0?x+1e7:x).join(',')
      if(!r.valley||ids.has(r.valley)||!Number.isSafeInteger(g)||g<1||points.has(code))throw Error('能谷名称、等价点重数或周期坐标有误')
      if(!r.evidence||!['accepted','ok','converged'].includes(r.status))throw Error('能谷需要来源和状态')
      ids.add(r.valley);points.add(code)
      return {id:r.valley,k,energy:Physics.number(r.energy_eV),g,source:r.evidence}
    })
    const edge=spanOf(entries.map(r=>r.energy))[type==='n'?0:1]
    return {name:cols.map(k=>first[k]).join(' / '),entries:entries.map(r=>({...r,delta:Math.abs(r.energy-edge)*1000})),refs:file.refs,task:file.task,run:file.run}
  })
}
function genericPlots(rows,file){
  return [...Physics.group(rows,r=>r.plot).values()].map(rs=>{
    const a=rs[0],keys=['plot','x_label','x_unit','y_label','y_unit']
    if(keys.some(k=>!a[k]||rs.some(r=>r[k]!==a[k]))||rs.some(r=>!r.series||!r.evidence))throw Error('缺少单位、标签、来源，或同图单位不一致')
    const grouped=[...Physics.group(rs,r=>r.series)],base=grouped[0][1],x=base.map(r=>Physics.number(r.x))
    if(x.length<2||x.some((n,i)=>i&&n<x[i-1])||x[0]===x.at(-1))throw Error('横轴至少两点，按顺序排列')
    const series=grouped.map(([name,vs])=>{
      if(vs.length!==base.length||vs.some((r,i)=>Physics.number(r.x)!==x[i]||r.break_before!==base[i].break_before||r.tick!==base[i].tick))throw Error('同图各序列的点与标签须对应')
      return {name,y:vs.map(r=>Physics.number(r.y))}
    })
    if(base.some((r,i)=>!['','0','1'].includes(r.break_before||'')||!i&&r.break_before==='1'))throw Error('断点标记须为 0 / 1，首点不可断开')
    return {title:a.plot,kind:'import',x,series,xlabel:a.x_label+' ('+a.x_unit+')',ylabel:a.y_label+' ('+a.y_unit+')',
      refs:file.refs,task:file.task,run:file.run,breaks:base.flatMap((r,i)=>r.break_before==='1'?[i]:[]),
      ticks:base.flatMap((r,i)=>r.tick?[[i,r.tick]]:[]),evidence:uniq(rs.map(r=>r.evidence)),note:'自定义坐标与单位，按表格原值展示。'}
  })
}
function loadTabular(file){
  const demo=!!file.demo,batch=++state.batchNo
  const src=taskOf(file.task)?.runs.find(r=>r.key===file.run)
  file.blocked=src?.stale?'关联来源已变化':src?.analysis_block
  const pack=data=>data.map(obj=>({...obj,demo,batch,file:file.name,manual:!!file.manual}))
  let target,items,page
  if(/\.json$/i.test(file.name)){
    const r=JSON.parse(file.body)
    if(!r.qe||typeof r.qe.stage!=='string'||typeof r.message!=='string'||!Number.isFinite(Date.parse(r.checked_at))||r.source!=='local-log'||r.scientific_release!==false)throw Error('仅接收监控插件 inspect.js 输出的本地日志 JSON')
    target=state.logs;items=[{stage:r.qe.stage,checked:r.checked_at,action:r.action,message:r.message.slice(0,600),tail:!!r.truncated,
      errors:Array.isArray(r.qe.errors)?r.qe.errors.filter(Number.isFinite).slice(-8):[],kappa:Array.isArray(r.qe.kappa_samples)?r.qe.kappa_samples.filter(Number.isFinite).slice(-8):[],refs:file.refs}]
    page='monitor'
  }else{
    const rows=Physics.csv(file.body),r=rows[0]
    if(file.blocked&&('valley' in r||'strain' in r||'k_invA' in r))throw Error(file.blocked+'，暂停能谷统计和拟合，请核查原件')
    if('scan' in r){
      const groupKey=JSON.stringify([file.task,file.run,demo,!!file.manual,Object.keys(r).sort()])
      const batches=state.scanInput.filter(g=>g.key===groupKey)
      const combined=[...batches.flatMap(g=>g.rows),...rows]
      const refs=uniq([...batches.flatMap(g=>g.refs),...file.refs])
      items=Physics.scans(combined,{...file,refs})
      for(const s of items){
        s.groupKey=groupKey;s.refs=refs
        if(file.blocked){s.partial=true;s.scope+=' '+file.blocked+'，仅作诊断。'}
      }
      state.scanInput.push({key:groupKey,rows,refs:file.refs})
      DB.scans=DB.scans.filter(s=>s.groupKey!==groupKey)
      target=DB.scans;page='scans'
    }else if('valley' in r){target=state.valleys;items=valleySets(rows,file);page='transport'}
    else if('plot' in r){target=DB.charts;items=genericPlots(rows,file);page='charts'}
    else if('strain' in r||'k_invA' in r){
      target=state.fits;items=Physics.fitSeries(rows,file);page='transport'
    }else{
      target=state.tables;items=Physics.transport(rows,file);page='transport'
      if(items.every(v=>!Object.keys(v.values).length))throw Error('未识别表头或单位，请使用模板列名')
    }
  }
  for(const item of pack(items))target.push(item)
  state.batches.push({batch,name:file.name,task:file.task,demo,manual:!!file.manual,refs:file.refs,count:items.length,page})
  return page
}
function importEmpty(title){
  return empty(title,'可导入本地数据表，或用独立的演示数据试用。',flow(btn('选择数据','import','','primary','upload'),btn('载入演示','sample')))
}
async function importFiles(e){
  const files=[...e.target.files];e.target.value=''
  const results=[]
  for(const f of files){
    try{
      if(f.size>8*1024**2||!/^[^.].*\.(csv|tsv|json)$/i.test(f.name)||/^(potcar|auth\.|plugin\.local\.)|password|credential|secret/i.test(f.name))throw Error('文件名或类型不支持，单表上限 8 MiB')
      const raw=await f.arrayBuffer(),body=new TextDecoder('utf-8',{fatal:true}).decode(raw)
      const hash=crypto.subtle?[...new Uint8Array(await crypto.subtle.digest('SHA-256',raw))].map(x=>x.toString(16).padStart(2,'0')).join(''):null
      const index=DB.files.push({path:f.name,modified:new Date(f.lastModified).toISOString(),size:f.size,sha256:hash,open:false,manual:true})-1
      let page
      try{page=loadTabular({name:f.name,body,manual:true,refs:[index],task:'',run:''})}
      catch(err){DB.files.pop();throw err}
      results.push([esc(f.name),tag('已读取','good'),btn(routes.find(x=>x[0]===page)[1],'lastBatch',state.batchNo,'link','arrow')])
    }catch(err){results.push([esc(f.name),tag('未载入','bad'),esc(err.message)])}
  }
  render();show('读取结果',table(['文件','状态','查看或原因'],results)+tip('仅在当前页面保留。请在分析页逐条检查工况与来源。'))
}
Object.assign(actions,{
  import(){
    show('导入本地数据',tip('只在本机浏览器中读取所选文件。CSV / TSV 请用 UTF-8。支持多选，不写回原始文件。')+
      flow(btn('选择文件','choose','','primary','upload'),btn('载入演示','sample'),btn('清除临时导入','clearImported'))+
      '<h3>表格模板</h3><p>模板含虚构例子，请替换后再导入。使用固定列名与单位。收敛表按扫描名称、变量、物性、单位及工况合并，新增档位须保持相同表头。其他表按文件分开。</p>'+
      '<div class="pills">'+Object.keys(examples).map(k=>btn(examples[k][0],'template',k,'chip','down')).join('')+'</div>'+
      '<h3>原生输出</h3><p>支持插件导出的 transport.csv、*_mu_tau.csv、tau.csv、ke_A.csv、zt_peak.csv 等表，以及监控插件 inspect.js 生成的 JSON。缺条件的行仅展示原始值。</p>'+
      '<p>动力学矩阵、matdyn 位移、能带和 DOS 可在启动时用 --data 选目录并提供 plots.json。详见工作台 README。</p>'+
      (state.batches.length?table(['已读取','条目 / 组','打开'],state.batches.map(b=>[esc(b.name),b.count,btn('查看','lastBatch',b.batch,'link')])):''))
  },
  template(name){exportCSV(name+'-示例',sample(name))},
  choose(){$('#files').click()},
  lastBatch(id){
    const b=state.batches.find(b=>b.batch===+id)
    if(b.task&&state.task&&b.task!==state.task)actions.task(b.task)
    state.demo=b.demo
    state.fitIndex=state.fits.filter(analysisScope).findIndex(f=>f.batch===b.batch)
    state.trTab=state.fitIndex>=0?'fits':state.valleys.some(f=>f.batch===b.batch)?'valleys':'values'
    state.trFilter=!b.demo&&state.tables.some(t=>t.batch===b.batch)?{batch:String(b.batch)}:{}
    state.trA=state.trB=state.trGroup=state.trPage=state.focus=undefined
    state.scan=DB.scans.findIndex(s=>s.batch===b.batch)
    if(state.scan<0)state.scan=DB.scans.findIndex(s=>analysisScope(s)&&s.refs?.some(i=>b.refs.includes(i)))
    state.chart=DB.charts.findIndex(s=>s.batch===b.batch)
    state.activeBatch=b.batch;state.scanKey=state.plotRange=undefined
    go(b.page)
  },
  sample(){
    if(!state.batches.some(b=>b.demo)){
      for(const k of Object.keys(examples)){
        const body=sample(k).map(row=>row.join(',')).join('\n')
        loadTabular({name:'演示-'+k+'.csv',body,task:'',run:'',refs:[],manual:true,demo:true})
      }
    }
    state.demo=true
    const page=state.page==='scans'?'scans':state.page==='charts'?'charts':'transport'
    actions.lastBatch(state.batches.find(b=>b.demo&&b.page===page).batch)
    toast('演示为合成数据，单独显示，不参与实际分析。')
  },
  clearImported(){
    if(!state.batches.some(b=>b.manual)){toast('没有临时导入');return}
    for(const key of ['tables','logs','fits','valleys','batches'])state[key]=state[key].filter(x=>!x.manual)
    DB.scans=DB.scans.filter(x=>!x.manual);DB.charts=DB.charts.filter(x=>!x.manual)
    DB.files=DB.files.filter(x=>!x.manual);state.scanInput=state.scanInput.filter(x=>!JSON.parse(x.key)[3])
    state.demo=false;state.trFilter={};state.activeBatch=state.scan=state.chart=undefined;closeDialog();render()
    toast('已清除临时导入和演示数据')
  }
})
