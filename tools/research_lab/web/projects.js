const displayStates={reserved:'已预留',submitting:'提交中',unknown:'回执待查',queued:'排队中',running:'运行中',ended:'程序结束',
  technical:'技术验收',scientific:'科学验收',accepted:'独立复核',failed:'失败',abandoned:'放弃',rejected:'退回',invalidated:'失效'}
const pending=['reserved','submitting','queued','running','unknown']
const failStates=['failed','rejected']
const isActive=j=>pending.includes(j.state)
const stateTag=s=>tag(displayStates[s]||'未匹配',failStates.includes(s)||s==='invalidated'?'bad':pending.includes(s)?'warn':['technical','scientific','accepted'].includes(s)?'good':'')
const dateText=s=>{
  if(!s||!Number.isFinite(Date.parse(s)))return '未知'
  const d=new Date(s)
  return new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,16).replace('T',' ')
}
const stampValue=s=>esc(dateText(s))
const newest=arr=>[...arr].sort((a,b)=>(b.updated||'').localeCompare(a.updated||''))
const totalOf=(items,get)=>items.reduce((a,r)=>a+(get(r)||0),0)
const labelRun=r=>nameOf(r.task)+' / '+shortRun(r)
const searchInput=(id,placeholder,value='')=>'<label class="search">'+icon('search')+'<input type="search" id="'+id+'" placeholder="'+esc(placeholder)+'" aria-label="'+esc(placeholder)+'" value="'+esc(value)+'"></label>'
const allAlerts=()=>tasks().flatMap(t=>t.alerts.map(v=>({...v,task:t.key})))
const allIssues=r=>r.issue_ids.map(id=>DB.problems.find(p=>p.id===id)||{id})
const checkTag=s=>tag(s,s==='一致'?'good':s.endsWith('变化')?'bad':'warn')
function shortAlerts(items){
  return items.map(v=>{
    const r=taskOf(v.task)?.runs.find(r=>r.key===v.run)
    return '<div class="alert-row"><span class="attention">'+icon('alert',16)+'</span><div>'+esc(v.text)+'<div class="meta">'+esc(nameOf(v.task))+' · '+(r?runBtn(r):source(v.source))+'</div></div></div>'
  }).join('')||tip('未发现已覆盖类型的冲突。')
}
function projectCard(t){
  const active=t.jobs.filter(isActive),records=t.runs.length
  const groups=[['待查或排队',active.length,'#dca254'],['结束与验收',t.jobs.filter(j=>['ended','technical','scientific','accepted'].includes(j.state)).length,'#14877e'],
    ['失败或退回',t.jobs.filter(j=>failStates.includes(j.state)).length,'#d8746a'],['其他',t.jobs.filter(j=>['abandoned','invalidated'].includes(j.state)).length,'#b6c5cf']]
  return '<article class="project">'+
    '<div class="spread"><div class="row-key"><span class="round-icon">'+icon('atom',22)+'</span><div><h3>'+esc(t.material)+'</h3>'+muted(t.method+' / '+t.name)+'</div></div>'+btn('查看记录','task',t.key,'tiny','arrow')+'</div>'+
    '<p class="task-text">'+esc(short(t.status,122))+'</p>'+
    '<div class="breakdown">'+groups.map(([label,value,color])=>'<div style="width:'+(100*value/(t.jobs.length||1))+'%;background:'+color+'" title="'+label+' '+value+'"></div>').join('')+'</div>'+
    '<div class="legend">'+groups.map(([label,value,color])=>'<span><i style="background:'+color+'"></i>'+label+' '+value+'</span>').join('')+'</div>'+
    '<div class="spread footer-line">'+muted('最近记录 '+time(t.latest)+' · '+records+' 份')+
    flow(...t.refs.filter(i=>['STATUS.md','TASK.md'].includes(fileName(i))).map(i=>source(i)))+'</div></article>'
}
views.home=()=>{
  const items=tasks(),runs=getRuns(),jobs=getJobs(),alerts=allAlerts()
  const mats=uniq(items.map(t=>t.material)),figs=DB.charts.filter(c=>scope(c)&&!c.demo),g=figs[0]
  const heading=header('项目总览','从本机记录追踪计算进度、数据来源和需要核对的差异。',btn('查看关系','relations','','','graph'))
  const stats=metrics(metric('材料与任务',mats.length+' / '+items.length,'本地任务目录','stack'),
    metric('计算记录',runs.length,'分类快照 '+jobs.length+' 行','runs'),
    metric('快照中待跟进',jobs.filter(isActive).length,'含排队、运行和回执待查','clock'),
    metric('需要核对',alerts.length,'记录与快照提示','alert'))
  const figure=g?panel(g.title,'<div id="preview"></div><div class="spread">'+muted(g.ylabel+' · '+g.x.length+' 点')+btn('打开图谱','figure',DB.charts.indexOf(g),'link','arrow')+'</div>',
    tag(nameOf(g.task))):panel('本地分析',flow(btn('科研图谱','go','charts','','chart'),btn('声子振动','go','modes','','atom'),btn('输运分析','go','transport','','stack')))
  const recent=panel('最近更新',table(['计算记录','分类状态','修改时间'],newest(runs).slice(0,6).map(r=>[
    runBtn(r,short(labelRun(r),46)),stateTag(r.state),esc(time(r.updated))])),btn('全部记录','go','runs','link','arrow'))
  const tasksHTML='<div class="panel projects"><div class="panel-title"><h3>计算任务</h3>'+btn('历史作业','go','monitor','link','monitor')+'</div>'+items.map(projectCard).join('')+'</div>'
  const alertHTML=panel('需要核对',shortAlerts(alerts.slice(0,3)),btn('全部 '+alerts.length,'alerts','','link','arrow'))
  $('#content').innerHTML=heading+(DB.tasks.length?stats+'<div class="overview"><div class="stack">'+tasksHTML+recent+'</div><div class="stack">'+figure+alertHTML+
    panel('记录时间','<div class="spread">总览生成'+muted(dateText(DB.snapshot))+'</div>'+items.map(t=>'<div class="spread">'+esc(t.name)+' 分类页'+muted(t.snapshot.map(dateText).join(' / ')||'未知')+'</div>').join('')+
      '<p class="note">读取本地台账快照和 RUN 文件，未连接服务器。文件修改时间只能提示可能的滞后。</p>')+'</div></div>':
    '<div class="stack">'+tip('当前为独立分析模式。可通过 --root 读取项目记录。')+figure+importEmpty('导入数据开始分析')+'</div>')+
    (DB.issues.length?flow(btn('读取提示 · '+DB.issues.length,'issues','','','info')):'')
  if(g)mountPlot('preview',g,{width:508,height:253,compact:true,noLegend:true,onSelect:()=>actions.figure(DB.charts.indexOf(g))})
}
function paramsTable(r){
  const p=r.params
  const keys=uniq(['plan','input','observed'].flatMap(k=>Object.keys(p[k]))).sort()
  const cell=v=>v==null?muted('—'):'<code>'+esc(v)+'</code>'
  return keys.length?table(['参数','参数卡','输入','输出回显'],keys.map(k=>[esc(k)+(p.mismatch.includes(k)?tag('有差异','warn'):''),cell(p.plan[k]),cell(p.input[k]),cell(p.observed[k])])):
    tip('本次记录未发现可规范化的参数。请通过来源文件核对。')
}
function relatives(r){
  const t=taskOf(r.task)
  return [t.runs.filter(x=>r.links.includes(x.key)),t.runs.filter(x=>x.links.includes(r.key))]
}
function linked(r){
  const [up,down]=relatives(r)
  const buttons=vs=>vs.length?vs.map(v=>runBtn(v,shortRun(v),'chip')).join(''):muted('未定位')
  return '<div class="chain"><div><small>引用的记录</small>'+buttons(up)+'</div>'+icon('arrow')+'<div><small>当前记录</small><b>'+esc(shortRun(r))+'</b></div>'+icon('arrow')+'<div><small>指向本次的记录</small>'+buttons(down)+'</div></div>'+
    '<p class="note">来自清单路径和记录内的相对链接。引用也可能是对照或历史说明，是否存在实际数据依赖需核对原件。</p>'
}
function checks(r){
  const probs=allIssues(r)
  const list=r.checks
  return (list.length?table(['文件或路径','本次比对','依据'],list.map(c=>[
    c.source!=null?source(c.source,short(c.path,90)):esc(c.path),checkTag(c.check),source(c.manifest)])):tip('没有可解析的摘要清单。不能据此确认来源完整性。'))+
    (probs.length?'<h3>问题与反馈</h3>'+flow(...probs.map(p=>p.source!=null?source(p.source,p.id+' '+p.name):tag(p.id))):'')+
    '<h3>关联文件</h3>'+refs(r.refs)
}
function stages(r){
  const order=['ended','technical','scientific','accepted'],idx=order.indexOf(r.state)
  return '<div class="stages">'+order.map((s,i)=>'<span class="'+(idx>=i?'done':'')+'">'+icon(idx>=i?'check':'clock',15)+displayStates[s]+'</span>').join('')+'</div>'+
    '<p class="note">按本地分类页记录显示验收阶段。'+(r.exit!=null?'退出码 '+r.exit+'。':'未定位退出码。')+(r.params.program_end==null?'未定位程序结束标志。':r.params.program_end?'见程序结束标志。':'未见程序结束标志。')+' 不在工作台重新签核。</p>'
}
function showRun(id){
  const r=DB.runs[+id]
  if(!r)return
  const plots=DB.charts.flatMap((c,i)=>r.key===c.run&&r.task===c.task?[btn(c.title,'figure',i,'chip','chart')]:[])
  const modes=DB.modes.flatMap((m,i)=>r.key===m.run&&r.task===m.task?[btn('振型 '+m.points.length+' q','toMode',i+'|0|0','chip','atom')]:[])
  const scan=DB.scans.flatMap((s,i)=>r.task===s.task&&s.points.some(p=>p.run===r.key)?[btn(s.xlabel,'fromRunScan',i,'chip','wave')]:[])
  const message=r.error?tip('首条线索 · '+r.error.type+' '+(r.error.marker||'')+(r.error.line?' · 第 '+r.error.line+' 行':''),true)+source(r.error.source):''
  show(labelRun(r),
    flow(stateTag(r.state),tag(r.job||'未定位作业号'),tag(dateText(r.updated)),source(r.source,'打开记录'),btn('对比参数','compareRun',r.index,'tiny','diff'),
      btn('来源 JSON','runExport',r.index,'tiny','down'))+'<h3>'+esc(r.title)+'</h3><p>'+esc(r.summary)+'</p>'+stages(r)+
    (r.stale?tip('关联来源可能失效，暂停引用并核查下游。',true):'')+r.notes.map(n=>tip(n,true)).join('')+message+
    flow(...plots,...modes,...scan)+'<h3>上下游关系</h3>'+linked(r)+
    '<details><summary>参数卡、输入和回显</summary>'+paramsTable(r)+'</details><details open><summary>来源与清单 · '+r.checks.length+' 项</summary>'+checks(r)+'</details>')
}
function showSource(v){
  const i=+v,f=DB.files[i]
  if(!f)return
  const runs=DB.runs.filter(r=>r.refs.includes(i)||r.checks.some(c=>c.source===i||c.manifest===i))
  const plots=DB.charts.flatMap((c,j)=>c.refs?.includes(i)?[btn(c.title,'figure',j,'chip','chart')]:[])
  const modes=DB.modes.flatMap((m,j)=>{
    const a=m.points.findIndex(p=>p.source===i)
    return m.refs?.includes(i)||a>=0?[btn('打开振型 · '+nameOf(m.task),'toMode',j+'|'+Math.max(a,0)+'|0','chip','atom')]:[]
  })
  const scans=DB.scans.flatMap((s,j)=>s.points.some(p=>p.refs.includes(i))?[btn(s.name,'fromRunScan',j,'chip','wave')]:[])
  const tables=state.batches.filter(b=>b.refs.includes(i)).map(b=>btn(b.name,'lastBatch',b.batch,'chip'))
  const href=f.manual?'':localURI(i),path=f.manual?f.path:decodeURIComponent(href).replace(/^file:\/\/\//,'')
  const open=f.open&&href.startsWith('file:///')?'<a class="btn primary" rel="noopener noreferrer" target="_blank" href="'+esc(href)+'">'+icon('open')+'打开原件</a>':''
  show(fileName(i),'<div class="filepath">'+esc(path)+'</div>'+flow(open,f.manual?tag('临时导入'):btn('复制路径','copy',v,'','copy'),tag(bytes(f.size)),tag(dateText(f.modified)))+
    (f.conflict?tip('摘要或长度冲突，请查原件。',true):'')+
    '<h3>SHA-256</h3><div class="filepath">'+esc(f.sha256||'只登记路径和大小，未计算摘要')+'</div>'+
    '<h3>关联图表和数据</h3>'+((plots.length+modes.length+scans.length+tables.length)?flow(...plots,...modes,...scans,...tables):muted('未发现直接关联图表'))+
    '<h3>相关计算记录</h3>'+(runs.length?flow(...runs.map(r=>runBtn(r,labelRun(r),'chip'))):muted('未定位直接关联尝试'))+
    '<p class="note">来源路径和摘要以生成快照时为准。若本地文件移动或更新，请重新生成核查。可执行文件仅展示路径。</p>')
}

const stateOptions=items=>[['','全部'],...uniq(items.map(v=>v.state||'unset')).map(s=>[s,displayStates[s]||'未匹配'])]
function filterTable({id,title,fields,headers,renderRow,placeholder,rows,search,match=()=>true,tools='',limit=35}){
  const target=document.getElementById(id)
  const saved=state[id]||{}
  const opts=fields.map(([key,label,values])=>select(key,values,saved[key]||'',label))
  target.innerHTML=panel(title,flow(searchInput(id+'-search',placeholder,saved.term),...opts,tools)+'<div id="'+id+'-table"></div>')
  let page=saved.page||0
  function update(){
    const word=$('#'+id+'-search').value.toLowerCase().trim()
    const data=Object.fromEntries(fields.map(([k])=>[k,document.getElementById(k).value]))
    const items=rows.filter(r=>(!word||search(r).toLowerCase().includes(word))&&match(r,data))
    page=Math.max(0,Math.min(page,Math.ceil(items.length/limit)-1))
    state[id]={...data,term:word,page}
    const current=items.slice(page*limit,page*limit+limit)
    const control=flow(muted(items.length+' 项　'+(page+1)+' / '+Math.max(1,Math.ceil(items.length/limit))+' 页'),'<span class="spacer"></span>',
      btn('上页',id+'-next',-1,'tiny'),btn('下页',id+'-next',1,'tiny'))
    $('#'+id+'-table').innerHTML=items.length?table(headers,current.map(renderRow))+control:empty('没有匹配的记录','可修改关键词或筛选条件。')
    actions[id+'-csv']=()=>exportCSV(title,[headers,...items.map(r=>renderRow(r).map(cell=>{
      const element=document.createElement('template');element.innerHTML=cell??''
      return element.content.textContent.trim()
    }))])
  }
  actions[id+'-next']=delta=>{page+=Number(delta);update()}
  const reset=()=>{page=0;update()}
  bind(id+'-search','input',reset)
  for(const [key] of fields)bind(key,'change',reset)
  update()
}
function relations(){
  const groups=tasks().map(t=>{
    const rows=t.runs.filter(r=>r.links.length).map(r=>[runBtn(r),flow(...r.links.map(k=>runBtn(t.runs.find(x=>x.key===k),'','chip'))),r.stale?tag('待重新核查','bad'):muted('见原记录')])
    return panel(t.name,rows.length?table(['本次','引用或依赖','影响'],rows):tip('未找到可解析的引用边。'))
  })
  show('计算上下游关系',tip('仅展示同一任务内从记录链接和清单路径定位的关联。可能含对照记录，需查看原件确认依赖方向。')+groups.join(''))
}
Object.assign(actions,{
  source:showSource,run:showRun,relations,alerts(){show('需核对的记录',shortAlerts(allAlerts()))},
  task(id){state.task=id;state.runList={};state.a=state.b=state.chart=state.modeIndex=state.q=state.branch=undefined
    Object.assign(motion,{secondary:null,selected:[],rep:[1,1,1],compare:null});go('runs')},
  runExport(i){const r=DB.runs[+i];exportJSON(shortRun(r)+'-来源',provenance(r.task,r.key,r.refs))},
  compareRun(i){state.a=+i;state.b=undefined;go('diff')},
  fromRunScan(id){state.scan=+id;state.demo=!!DB.scans[+id].demo;state.scanKey=undefined;go('scans')}
})
views.runs=()=>{
  const runs=newest(getRuns())
  $('#content').innerHTML=header('计算记录','以本地每份 RUN 或结果说明为一条记录，点开可定位输入、输出、参数与问题。',flow(btn('上下游','relations','','','graph'),btn('参数对比','go','diff','primary','diff')))+
    metrics(...[['ended','程序结束'],['technical','技术验收'],['scientific','科学验收'],['accepted','独立复核']].map(([key,title])=>metric(title,runs.filter(r=>r.state===key).length,'当前分类 · 互斥计数',key==='ended'?'clock':'check')))+
    '<div id="runList"></div>'
  filterTable({id:'runList',title:'尝试与派生结果',placeholder:'搜索任务、作业号或参数',rows:runs,
    fields:[['run-state','记录状态',stateOptions(runs)],['run-step','阶段',[['','全部'],...uniq(runs.map(r=>r.step)).sort().map(x=>[x,x])]]],
    headers:['任务与尝试','作业号','验收记录','退出码','问题 / 提示','最近记录','操作'],
    search:r=>[labelRun(r),r.title,r.job,r.summary,...r.issue_ids,JSON.stringify(r.params)].join(' '),
    match:(r,q)=>(!q['run-state']||(r.state||'unset')===q['run-state'])&&(!q['run-step']||q['run-step']===r.step),
    renderRow:r=>[runBtn(r,short(labelRun(r),53)),esc(r.job||'—'),stateTag(r.state),r.exit??'—',r.stale?tag('来源变化','bad'):r.error?tag(r.error.type,'warn'):
      r.notes.length?tag(r.notes.length+' 个提示','warn'):esc(r.issue_ids.join(', ')||'—'),esc(time(r.updated)),btn('对比','compareRun',r.index,'tiny')],
    tools:btn('CSV','runList-csv','','tiny','down')})
}
const layerNames={plan:'参数卡',input:'实际输入',observed:'输出回显'}
function parameterDiff(a,b){
  const result=[]
  for(const key of Object.keys(layerNames)){
    const left=a.params[key],right=b.params[key]
    for(const k of uniq([...Object.keys(left),...Object.keys(right)]).sort()){
      const x=Object.hasOwn(left,k)?left[k]:null,y=Object.hasOwn(right,k)?right[k]:null
      result.push({layer:key,key:k,x,y,flag:x==null||y==null?'缺一侧':x===y?'相同':'变化'})
    }
  }
  return result
}
views.diff=()=>{
  const items=newest(getRuns())
  const title=header('参数对比','同一层对比两次尝试，参数卡、实际输入和输出回显单独展示。',btn('交换两侧','swap','','','diff'))
  if(items.length<2){$('#content').innerHTML=title+empty('需要至少两次尝试');return}
  const a=items.find(r=>r.index===state.a)||items.find(r=>Object.keys(r.params.input).length>4&&items.some(x=>x!==r&&r.task===x.task&&r.step===x.step))||items[0]
  const b=items.find(r=>r.index===state.b&&r!==a)||items.find(r=>r!==a&&a.task===r.task&&a.step===r.step)||items.find(r=>r!==a)
  state.a=a.index;state.b=b.index
  const data=parameterDiff(a,b),choices=items.map(r=>[r.index,labelRun(r)])
  const selectRow=(r,key)=>'<div class="grow">'+select('select-'+key,choices,r.index,'尝试 '+key)+flow(runBtn(r,'查看记录'),stateTag(r.state),tag(r.params.stage||r.step),
    r.params.mismatch.length?tag(r.params.mismatch.length+' 处内部差异','warn'):'')+'</div>'
  const caution=a.task!==b.task||a.step!==b.step?tip('跨任务或阶段，部分同名参数可能具有不同含义。',true):''
  const changed=uniq(data.filter(x=>x.flag==='变化').map(x=>x.key))
  $('#content').innerHTML=title+'<div class="toolbar">'+flow(selectRow(a,'A'),selectRow(b,'B'))+'</div>'+caution+
    (changed.length>1?tip('多个参数共同变化，无法只归因于一个参数。'+short(changed.join('、'),130),true):'')+'<div id="diffList"></div>'+
    panel('各次尝试内部核查','<details><summary>A · '+esc(labelRun(a))+'</summary>'+paramsTable(a)+'</details>'+
      '<details><summary>B · '+esc(labelRun(b))+'</summary>'+paramsTable(b)+'</details>')+
    tip('结构和长列表以摘要比较。参数未出现时保留空值，不自动补入软件默认值。')
  for(const k of ['A','B'])bind('select-'+k,'change',v=>{if(+v===state[k==='A'?'b':'a'])actions.swap();else{state[k.toLowerCase()]=+v;render()}})
  state.diffList??={'diff-kind':'different'}
  const code=x=>x==null?'—':'<code>'+esc(x)+'</code>'
  filterTable({id:'diffList',title:'差异明细 · '+changed.length+' 项值变化',placeholder:'搜索参数或取值',rows:data,
    fields:[['diff-layer','来源',[['','全部'],...Object.entries(layerNames)]],['diff-kind','范围',[['','全部'],['different','有差异或缺项'],['变化','仅值变化'],['缺一侧','缺一侧']]]],
    headers:['来源','参数名','A','B','结果'],search:r=>[r.key,r.x,r.y].join(' '),
    match:(r,q)=>(!q['diff-layer']||r.layer===q['diff-layer'])&&(!q['diff-kind']||(q['diff-kind']==='different'?r.flag!=='相同':q['diff-kind']===r.flag)),
    renderRow:r=>[layerNames[r.layer],esc(r.key),code(r.x),code(r.y),tag(r.flag,r.flag==='变化'?'warn':'')],tools:btn('CSV','diffList-csv','','tiny','down')})
}
actions.swap=()=>{[state.a,state.b]=[state.b,state.a];render()}
views.monitor=()=>{
  const jobs=getJobs(),active=jobs.filter(isActive),notes=allAlerts()
  const loaded=state.logs.length?panel('监控插件 · 已导入日志',table(['程序','读取时间','检查','进度与异常','来源'],state.logs.map((l,i)=>[
    esc(l.stage),stampValue(l.checked),tag(l.action,l.action==='failed'?'bad':'warn'),esc(l.message)+(l.tail?tag('末段'):'')+
      (l.errors?.length?'<br>误差 '+l.errors.map(v=>fmt(v)).join(' → '):'')+(l.kappa?.length?'<br>κ '+l.kappa.map(v=>fmt(v)).join(' → '):''),source(l.refs[0])]))):''
  $('#content').innerHTML=header('历史作业','本地分类快照与已转存的程序日志。要查看当前队列，请打开作业查询。',flow(btn('作业查询','go','jobs','','monitor'),btn('导入日志 JSON','choose','','primary','upload')))+
    metrics(metric('快照排队',jobs.filter(r=>r.state==='queued').length,'按原始分类','clock'),metric('快照运行',jobs.filter(r=>r.state==='running').length,'未在线核实','monitor'),
      metric('待核阶段',active.length,'包括回执不明','alert'),metric('本地日志',state.logs.length,'inspect.js 输出','folder'))+loaded+
    tip('分类和终态可能不一致。核对实际回执前不据此重投。只有同一作业同一阶段的多次进度观测才可估算阶段剩余时间。',true)+
    '<div id="jobList"></div>'+panel('分类与终态提示',shortAlerts(notes.slice(0,6)),btn('全部 '+notes.length,'alerts','','link'))
  state.jobList??={'job-group':active.length?'pending':''}
  filterTable({id:'jobList',title:'快照明细',rows:jobs,placeholder:'搜索作业号、尝试或状态',
    fields:[['job-group','显示',[['','全部'],['pending','待跟进'],['problem','失败与退回']]],['job-state','分类状态',stateOptions(jobs)]],
    headers:['作业号','任务 / 记录','分类状态','终态线索','快照时间','原件'],
    search:j=>[j.job,j.run,j.state,j.note,nameOf(j.task)].join(' '),
    match:(j,q)=>(!q['job-state']||j.state===q['job-state'])&&(!q['job-group']||(q['job-group']==='pending'?isActive(j):failStates.includes(j.state))),
    renderRow:j=>{
      const r=taskOf(j.task)?.runs.find(r=>r.key===j.run)
      return [esc(j.job||'未绑定'),r?runBtn(r,labelRun(r)):esc(nameOf(j.task)+' / '+(j.run||'未定位')),stateTag(j.state),
        r?.notes?.length?esc(short(r.notes[0],72)):j.note?esc(short(j.note,72)):r?.exit!=null?tag('退出 '+r.exit):'—',stampValue(j.snapshot),source(j.source,'分类页')]
    },tools:btn('CSV','jobList-csv','','tiny','down')})
}

function usageSummary(rows){
  const valid=rows.filter(r=>r.usage&&!r.usage.problem)
  const meter=k=>{
    const used=valid.filter(r=>Number.isFinite(r.usage[k]))
    const n=totalOf(used,r=>r.usage[k])
    return {count:used.length,value:used.length?fmt(k==='wall_s'?n/3600:n,6):'—'}
  }
  return {wall:meter('wall_s'),cpu:meter('cpu_h'),alloc:meter('allocated_h'),n:valid.length}
}
function faultList(runs){
  const failed=runs.filter(r=>r.error)
  const buckets=[...Physics.group(failed,r=>r.error.type)].sort((a,b)=>b[1].length-a[1].length)
  const bars=buckets.map(([k,items],i)=>'<div class="bar"><span>'+esc(k)+'</span><div><i style="background:'+ink[i%ink.length]+';width:'+(100*items.length/failed.length)+'%"></i></div><b>'+items.length+'</b></div>').join('')
  const problemRows=DB.problems.map(p=>[source(p.source,p.id),esc(p.group),esc(p.name),esc(p.status),flow(...runs.filter(r=>r.issue_ids.includes(p.id)).map(r=>runBtn(r)))])
  return '<div class="two"><div>'+panel('失败记录按首条线索归类',bars||tip('当前没有关联失败证据。'),tag('共 '+failed.length+' 份'))+'</div>'+
    panel('统计口径',tip('仅统计可关联到 RUN 的失败、退回或非零退出记录。可能缺少服务器日志。关键词由本地日志或 RUN 描述提取，需回查原件定位根因。')+
      '<p>分类快照中标记失败或退回 '+getJobs().filter(j=>failStates.includes(j.state)).length+' 行，与可定位的尝试数量分开统计。</p>')+
    '</div><div id="faultList"></div>'+panel('问题中心 · 全项目',table(['编号','分组','说明','处理记录','当前范围的关联'],problemRows))
}
views.cost=()=>{
  const runs=getRuns(),all=usageSummary(runs),failed=usageSummary(runs.filter(r=>r.error)),tab=state.costTab||'usage'
  const note=x=>x.count+' / '+runs.length+' 份有读数'
  const tabs=tabbar('costTab',[['usage','资源统计'],['fault','故障与处理']],tab)
  const body=header('资源与故障','按本地资源回执核算，区分实际 CPU 时间、墙钟时间和申请的核时。',tabs)+
    metrics(metric('CPU 小时',all.cpu.value,note(all.cpu),'cpu'),metric('墙钟小时合计',all.wall.value,note(all.wall),'clock'),
      metric('申请核时',all.alloc.value,'失败记录占 '+failed.alloc.value+' 核时','chart'),
      metric('本地文件大小',bytes(totalOf(tasks(),t=>t.storage.bytes)),'已扫描的任务目录','folder'))
  if(tab==='fault'){
    $('#content').innerHTML=body+faultList(runs)
    const rows=runs.filter(r=>r.error)
    filterTable({id:'faultList',rows,title:'错误定位',placeholder:'搜索报错、作业或计算阶段',fields:[['error-type','线索',[['','全部'],...uniq(rows.map(r=>r.error.type)).map(s=>[s,s])]]],
      search:r=>[r.error.marker,r.key,r.job,r.error.type].join(' '),match:(r,q)=>!q['error-type']||r.error.type===q['error-type'],
      headers:['任务与尝试','作业号','分类','退出码','首条线索','定位','备注'],renderRow:r=>[
        runBtn(r,labelRun(r)),esc(r.job),esc(r.error.type),r.exit??'—',esc(r.error.marker||'无匹配'),source(r.error.source,fileName(r.error.source)+(r.error.line?' L'+r.error.line:'')),
        r.error.record_only?tag('仅记录描述','warn'):esc(r.issue_ids.join('、'))],tools:btn('CSV','faultList-csv','','tiny','down')})
    return
  }
  const groups=tasks().map(t=>{
    const u=usageSummary(t.runs)
    return [esc(t.name),u.n+' / '+t.runs.length,u.cpu.value,u.wall.value,u.alloc.value,bytes(t.storage.bytes)]
  })
  $('#content').innerHTML=body+panel('按任务汇总',table(['任务','有效回执 / 记录','CPU 小时','墙钟小时','申请核时','本地逻辑大小'],groups)+
    tip('同一资源块的重复字段只计一次。归属不明、跨记录重复或存在冲突的回执不累计。申请核时 = 墙钟时间 × 申请核数，不能代表站点账单。缺报按未知处理。'))+
    '<div id="costList"></div>'+tip('目录大小基于本地普通文件的逻辑字节数，排除备份、链接、受限文件及未转存的服务器文件。')
  filterTable({id:'costList',title:'按尝试核对',rows:[...runs].sort((a,b)=>(b.usage?.allocated_h??-1)-(a.usage?.allocated_h??-1)),placeholder:'搜索尝试、任务或作业号',
    fields:[['usage-in','回执',[['','全部'],['yes','可用'],['no','缺失或待核']]]],
    search:r=>[r.job,labelRun(r)].join(' '),match:(r,q)=>!q['usage-in']||!!(r.usage&&!r.usage.problem)===(q['usage-in']==='yes'),
    headers:['尝试','核数','墙钟 h','CPU h','核时','内存 MiB','本地大小','回执'],
    renderRow:r=>{
      const u=r.usage||{},ok=!u.problem
      return [runBtn(r,short(labelRun(r),46)),ok?u.cores:'—',fmt(ok?u.wall_s/3600:null),fmt(ok?u.cpu_h:null),fmt(ok?u.allocated_h:null),fmt(ok?u.mem_mib:null),bytes(r.storage.bytes),
        u.source==null?'—':source(u.source,u.problem||(u.repeated?'重复已折叠':'原件'))]
    },tools:btn('CSV','costList-csv','','tiny','down')})
}
actions.costTab=k=>{state.costTab=k;render()}
views.sources=()=>{
  const files=DB.files.flatMap((f,i)=>!state.task||f.path.startsWith(state.task+'/')||f.manual||!DB.tasks.some(t=>f.path.startsWith(t.key+'/'))?[{...f,i}]:[])
  const checks=getRuns().flatMap(r=>r.checks)
  const bad=checks.filter(c=>c.check!=='一致')
  $('#content').innerHTML=header('证据索引','按文件名、相对路径或 SHA-256 搜索。点开可反查图、数据、计算条件和上下游记录。',btn('读取提示 · '+DB.issues.length,'issues','','','info'))+
    metrics(metric('索引条目',count(files.length),'含未哈希的路径','folder'),metric('已有摘要',count(files.filter(f=>f.sha256).length),'SHA-256','check'),
      metric('清单核对',count(checks.length-bad.length)+' / '+count(checks.length),'按条目计数','runs'),metric('未核或有差异',bad.length,'含未定位和大文件','alert'))+
    (bad.length?'<details class="panel"><summary>需要回查的清单条目</summary>'+table(['路径','状态','来源清单'],bad.map(c=>[esc(c.path),checkTag(c.check),source(c.manifest)]))+'</details>':'')+
    '<div id="fileList"></div>'
  const pattern={plot:/\.(png|jpe?g|pdf)$/i,input:/\/input[s]?\/|\.in$|\.pbs$/i,output:/\/outputs?\/|\.(out|log|err)$/i,
    script:/\.(py|gp)$/i,record:/\.md$/i}
  filterTable({id:'fileList',rows:files,title:'本地文件',placeholder:'搜索文件、路径或摘要',fields:[['file-kind','类别',[['','全部'],['plot','图件'],['input','输入'],['output','输出'],['script','脚本'],['record','记录']]],
    ['file-status','摘要',[['','全部'],['hash','有摘要'],['unverified','未核'],['conflict','有冲突']]]],
    search:f=>f.path+' '+f.sha256,match:(r,q)=>{
      const f=q['file-status']
      return (!q['file-kind']||pattern[q['file-kind']].test(r.path))&&(!f||(f==='hash'?!!r.sha256:f==='unverified'?!r.sha256:r.conflict))
    },headers:['文件','来源路径','大小','修改时间','SHA-256'],
    renderRow:f=>[source(f.i),'<span class="path-cell">'+esc(f.path)+'</span>',bytes(f.size),stampValue(f.modified),
      f.conflict?tag('冲突','bad'):f.sha256?'<code title="'+esc(f.sha256)+'">'+f.sha256.slice(0,12)+'</code>':'—'],tools:btn('CSV','fileList-csv','','tiny','down')})
}
