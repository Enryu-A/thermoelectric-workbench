const elementColors={Ba:'#4774de',Al:'#af73d7',Ag:'#7b92a8',S:'#df9a18',O:'#df5063',C:'#485662',H:'#b3c6cf',Si:'#cf8559'}
function elementColor(name){return Object.hasOwn(elementColors,name)?elementColors[name]:ink[[...name].reduce((n,c)=>n+c.charCodeAt(0),0)%ink.length]}
const vectorText=v=>'('+v.map(x=>fmt(x,5)).join(', ')+')'
const modeLabel=(f,i)=>'#'+(i+1)+'　'+(f<0?'虚频 ': '')+fmt(f,6)+' THz'
const defaultCam=()=>({yaw:-.59,pitch:.42,zoom:1})
const motion={...defaultCam(),playing:!matchMedia('(prefers-reduced-motion: reduce)').matches,amp:.25,hz:.55,phase:0,
  arrows:true,bonds:true,labels:true,rep:[1,1,1],selected:[],angle:45,shift:0,secondary:null,weight:'d',compare:null}
function nearBonds(atoms){
  if(atoms.length>520)return []
  const {norm,sub}=Crystal
  const pairs=[],min=Array(atoms.length).fill(Infinity)
  for(let i=0;i<atoms.length;i++)for(let j=0;j<i;j++){
    const d=norm(sub(atoms[i].xyz,atoms[j].xyz))
    if(d<.1||d>4)continue
    min[i]=Math.min(min[i],d);min[j]=Math.min(min[j],d)
    pairs.push([i,j,d])
  }
  return pairs.filter(([i,j,d])=>d<=1.16*Math.min(min[i],min[j]))
}
function crystalView(canvas,scene,title,f,selection){
  const ctx=canvas.getContext('2d',{alpha:false})
  const {add,sub,mul,norm,dot,disp}=Crystal
  const bonds=nearBonds(scene.atoms),hits=[]
  let w,h,drag=null,dirty=true,selected=selection?motion.selected:[]
  function resize(){
    const scale=Math.min(2,window.devicePixelRatio||1)
    w=canvas.clientWidth||500;h=canvas.clientHeight||410
    if(!motion.recording){canvas.width=Math.round(w*scale);canvas.height=Math.round(h*scale)}
    dirty=true
  }
  const obs=new ResizeObserver(resize);obs.observe(canvas);resize()
  function line(a,b,color,size=1,dotted=false){
    ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y)
    ctx.strokeStyle=color;ctx.lineWidth=size;ctx.lineCap='round';if(dotted)ctx.setLineDash([4,5]);ctx.stroke()
    if(dotted)ctx.setLineDash([])
  }
  function arrow(a,b,color,size){
    const theta=Math.atan2(b.y-a.y,b.x-a.x),r=Math.min(9,Math.hypot(b.x-a.x,b.y-a.y)*.55)
    line(a,b,color,size);ctx.fillStyle=color;ctx.beginPath();ctx.moveTo(b.x,b.y)
    for(const sign of [-1,1])ctx.lineTo(b.x-r*Math.cos(theta+sign*.47),b.y-r*Math.sin(theta+sign*.47))
    ctx.closePath();ctx.fill()
  }
  function label(s,x,y,co='#23465b',size=12,weight=600){
    ctx.font=weight+' '+size+'px "Segoe UI","Microsoft YaHei",sans-serif'
    ctx.fillStyle=co;ctx.fillText(s,x,y)
  }
  function draw(phase,force=false){
    if(!force&&!dirty&&!motion.playing&&!motion.recording)return
    dirty=false;hits.length=0
    const cy=Math.cos(motion.yaw),sy=Math.sin(motion.yaw),cp=Math.cos(motion.pitch),sp=Math.sin(motion.pitch)
    const scale=Math.min(w*.432,h*.413)*motion.zoom/scene.radius
    const project=v=>{
      const [x,y,z]=v,side=x*cy+y*sy,dy=y*cy-x*sy,up=z*cp+dy*sp,depth=z*sp-dy*cp
      const k=scale/(1-.13*depth/scene.radius)
      return {x:w/2+k*side,y:h*.51-k*up,z:depth,k}
    }
    const camera=v=>project(sub(v,scene.center))
    ctx.setTransform(canvas.width/w,0,0,canvas.height/h,0,0)
    const bg=ctx.createRadialGradient(w*.5,h*.4,1,w*.5,h*.4,Math.max(w,h)*.7)
    bg.addColorStop(0,'#ffffff');bg.addColorStop(1,'#e8f1f3');ctx.fillStyle=bg;ctx.fillRect(0,0,w,h)
    ctx.fillStyle='#dbe6e8'
    for(let x=15;x<w;x+=22)for(let y=16;y<h;y+=22)ctx.fillRect(x,y,1.15,1.15)
    const corners=scene.bounds.map(camera)
    for(let i=0;i<8;i++)for(const bit of [1,2,4])if(!(i&bit)){
      const a=corners[i],b=corners[i|bit]
      line(a,b,a.z+b.z<0?'#adc2cb':'#7997a3',1.22,a.z+b.z<0)
    }
    const atoms=scene.atoms.map((atom,index)=>{
      const d=disp(atom,phase,motion.amp)
      const p=camera(add(atom.xyz,d))
      const radius=({Ag:.384,Ba:.48,S:.316,Al:.335})[atom.name]||.32
      return {...p,index,atom,d,r:Math.max(2.2,radius*p.k)}
    })
    if(motion.bonds)for(const [a,b] of bonds){
      const s=Math.max(1.3,atoms[a].k*.082)
      line(atoms[a],atoms[b],'#8499a788',s+1.3);line(atoms[a],atoms[b],'#ccdadd',s*.57)
    }
    const arrowColor=f<0?'#c93642':'#00776f'
    for(const p of atoms.sort((a,b)=>a.z-b.z)){
      const {atom,index,r,x,y}=p
      if(x+r<0||x-r>w||y+r<0||y-r>h)continue
      const color=elementColor(atom.name)
      hits.push(p)
      const g=ctx.createRadialGradient(x-.36*r,y-.42*r,r*.02,x-r*.1,y-r*.08,r*1.16)
      g.addColorStop(0,'#f9feff');g.addColorStop(.18,color+'c9');g.addColorStop(.63,color);g.addColorStop(1,'#273f52')
      ctx.beginPath();ctx.arc(x,y,r,0,2*Math.PI);ctx.fillStyle=g;ctx.fill()
      if(selected.includes(index)){
        ctx.beginPath();ctx.arc(x,y,r+3,0,2*Math.PI);ctx.strokeStyle='#007f78';ctx.lineWidth=2;ctx.stroke()
      }
      if(motion.labels&&(atoms.length<=42||selected.includes(index))){
        const caption=atom.name+(atom.i+1)
        ctx.lineWidth=3;ctx.strokeStyle='#ffffffed';ctx.font='600 12px "Segoe UI"'
        ctx.strokeText(caption,x+r*.7,y-r*.85);label(caption,x+r*.7,y-r*.85)
      }
    }
    if(motion.arrows&&atoms.length<=520){
      for(const p of atoms){
        const zero=camera(p.atom.xyz)
        const dx=p.x-zero.x,dy=p.y-zero.y,dr=Math.hypot(dx,dy)
        if(dr<.32)continue
        const base={x:p.x+dx/dr*(p.r+2),y:p.y+dy/dr*(p.r+2)}
        arrow(base,{x:base.x+dx*2.25,y:base.y+dy*2.25},arrowColor,Math.min(2.6,Math.max(1,p.r*.13)))
      }
    }
    const picks=selected.map(i=>hits.find(p=>p.index===i)).filter(Boolean)
    for(let i=1;i<picks.length;i++)line(picks[i-1],picks[i],'#094765',1.8,true)
    const o={x:43,y:h-46}
    for(const [i,c] of ['#d25d56','#1c8a73','#526dcc'].entries()){
      const t=project(mul(scene.cell[i],1/norm(scene.cell[i])))
      const dx=(t.x-w/2)/t.k,dy=(t.y-h*.51)/t.k
      arrow(o,{x:o.x+dx*26,y:o.y+dy*26},c,1.8)
      label('abc'[i],o.x-3+dx*34,o.y+4+dy*34,c)
    }
    label(title,16,23,'#315568',12)
    label(fmt(f,6)+' THz'+(f<0?'  ·  虚频形变':''),16,44,arrowColor,14,650)
    const mark=scene.rep.join(' × ')+'  ·  '+scene.atoms.length+' atoms'
    label(mark,Math.max(80,w-mark.length*6-22),h-16,'#577582',11,500)
    if(selected.length&&selection){
      const pts=selected.map(i=>scene.atoms[i])
      const now=pts.map(a=>add(a.xyz,disp(a,phase,motion.amp)))
      const names=pts.map(p=>p.name+(p.i+1)+' ['+p.R.join('')+']').join(' — ')
      const distance=now.length>=2?'　d₁₂ = '+fmt(norm(sub(now[0],now[1])),5)+' Å':'　'+vectorText(now[0])+' Å'
      const angle=()=>{
        const a=sub(now[0],now[1]),b=sub(now[2],now[1])
        return '　∠123 = '+fmt(180/Math.PI*Math.acos(Math.max(-1,Math.min(1,dot(a,b)/(norm(a)*norm(b))))),5)+'°'
      }
      selection.textContent=names+distance+(now.length===3?angle():'')
    }
  }
  canvas.addEventListener('pointerdown',e=>{
    drag={x:e.clientX,y:e.clientY,yaw:motion.yaw,pitch:motion.pitch};canvas.setPointerCapture(e.pointerId)
  })
  canvas.addEventListener('pointermove',e=>{
    if(!drag)return
    motion.yaw=drag.yaw+(e.clientX-drag.x)*.009
    motion.pitch=drag.pitch+(e.clientY-drag.y)*.009
    dirty=true
  })
  canvas.addEventListener('pointercancel',()=>drag=null)
  canvas.addEventListener('pointerup',e=>{
    if(!drag)return
    if(Math.hypot(e.clientX-drag.x,e.clientY-drag.y)<5&&selection){
      const b=canvas.getBoundingClientRect()
      const p=[...hits].reverse().find(p=>Math.hypot(e.clientX-b.left-p.x,e.clientY-b.top-p.y)<=p.r+6)
      if(!p||selected.length===3)selected.length=0
      if(p){if(selected.includes(p.index))selected.splice(selected.indexOf(p.index),1);else selected.push(p.index)}
      if(!selected.length)selection.textContent='点选最多三个原子，查看瞬时位置、距离和夹角。'
      dirty=true
    }
    drag=null
  })
  canvas.addEventListener('wheel',e=>{
    e.preventDefault();motion.zoom=Math.max(.35,Math.min(5,motion.zoom*Math.exp(-.001*e.deltaY)));dirty=true
  },{passive:false})
  draw(motion.phase,true)
  return {draw,dispose:()=>obs.disconnect()}
}

const slider=(id,label,val,min,max,step,after='')=>'<label class="slider"><span>'+esc(label)+'</span><input id="'+id+'" type="range" min="'+min+'" max="'+max+'" step="'+step+'" value="'+val+'"><output id="'+id+'-v">'+esc(val+after)+'</output></label>'
const toggle=(label,k)=>'<label class="toggle"><input type="checkbox" id="show-'+k+'" '+(motion[k]?'checked':'')+'>'+label+'</label>'
function participation(s,u){
  const {atoms,groups}=Crystal.weights(s,u)
  const k=motion.weight
  const bars=groups.sort((a,b)=>b[k]-a[k]).map(g=>{
    const color=elementColor(g.name)
    return '<div class="bar"><span><i style="background:'+color+'"></i>'+esc(g.name)+' × '+g.count+'</span><div><i style="width:'+Math.min(g[k],100)+'%;background:'+color+'"></i></div><b>'+fmt(g[k],4)+'%</b></div>'
  }).join('')
  return panel('元素参与度',bars+'<p class="note small">'+(k==='d'?'按 ∑|u|² 归一，统计整个位移模。':'按 ∑M|u|² 归一，已考虑各原子质量。')+' 仅描述当前选取的振型。</p>'+
    '<details><summary>各原子明细</summary>'+table(['原子','位移²','质量加权'],atoms.map((a,i)=>[esc(a.name)+(i+1),fmt(a.d,5)+'%',fmt(a.m,5)+'%']))+'</details>',
    tabbar('weight',[['d','位移²'],['m','质量加权']],k))
}
function getMode(){
  const i=state.modeIndex,m=DB.modes[i],p=m.points[state.q],mode=p.modes[state.branch]
  const u=Crystal.combine(m.structure,p.modes,state.branch,motion.secondary,motion.angle*Math.PI/180,motion.shift*Math.PI/180)
  const model=Crystal.scene(m.structure,u,p.q,motion.rep)
  return {i,m,p,mode,u,model}
}
function saveMode(id){
  const {i,m,p,mode,u,model}=getMode()
  const name=(taskOf(m.task)?.name||'mode')+'-q'+p.index+'-v'+(state.branch+1)+(motion.secondary!=null?'-mix':'')
  const info={...provenance(m.task,m.run,m.refs||[p.source]),kind:m.kind,q_crystal:p.q,index:p.index,
    mode:state.branch+1,frequency_THz:mode.f,mix:motion.secondary==null?null:{mode:motion.secondary+1,
      angle_deg:motion.angle,relative_phase_deg:motion.shift},phase_rad:motion.phase,amplitude_A:motion.amp,rep:motion.rep,
    structure:m.structure,normalized_displacements:u,weights:Crystal.weights(m.structure,u),approximate:true}
  if(id==='json')return exportJSON(name,info)
  if(id==='png')return $('#crystal').toBlob(blob=>blob?download(name+'.png',blob):toast('导出失败'))
  if(id==='plus'||id==='minus'){
    motion.playing=false;syncPlay()
    const amp=motion.amp*(id==='plus'?1:-1)
    return download(name+'-'+id+'.xyz',Crystal.xyz(model,motion.phase,amp,'branch='+(state.branch+1)+' frequency_THz='+mode.f+' mixed='+(motion.secondary!=null?'T':'F')))
  }
  if(motion.recording)return
  const canvas=$('#crystal')
  const mime=['video/webm;codecs=vp9','video/webm;codecs=vp8','video/webm'].find(t=>window.MediaRecorder?.isTypeSupported(t))
  if(!mime||!canvas.captureStream)throw Error('浏览器不支持 WebM 录制，请用支持 MediaRecorder 的浏览器。')
  const chunks=[],stream=canvas.captureStream(30)
  let recorder
  try{recorder=new MediaRecorder(stream,{mimeType:mime,videoBitsPerSecond:5000000})}
  catch(e){stream.getTracks().forEach(t=>t.stop());throw e}
  const before=motion.playing;motion.playing=true;motion.recording=recorder;syncPlay()
  recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)}
  recorder.onstop=()=>{
    stream.getTracks().forEach(t=>t.stop())
    if(motion.recording===recorder){motion.recording=null;motion.playing=before;syncPlay()}
    if(!recorder.cancelled&&chunks.length){download(name+'.webm',new Blob(chunks,{type:'video/webm'}));toast('振动视频已导出')}
    else if(!recorder.cancelled)toast('没有录到画面，请保持页面可见。')
  }
  recorder.start()
  setTimeout(()=>{if(recorder.state==='recording')recorder.stop()},6000)
  toast('正在录制 6 秒 WebM，切换页面或模式会取消。')
}
function syncPlay(){
  const el=$('[data-act="play"]')
  if(el)el.innerHTML=icon(motion.playing?'pause':'play')+(motion.playing?'暂停':'播放')
  const rec=$('[data-act="saveMode"][data-id="clip"]')
  if(rec){rec.disabled=!!motion.recording;rec.textContent=motion.recording?'录制中…':'视频'}
}
function setMode(i,q,j){
  state.modeIndex=i;state.q=q;state.branch=j
  Object.assign(motion,{secondary:null,selected:[],rep:[1,1,1],phase:0})
  go('modes')
}
Object.assign(actions,{
  toMode(v){setMode(...v.split('|').map(Number))},
  saveMode,play(){if(motion.recording)return;motion.playing=!motion.playing;syncPlay()},
  weight(v){motion.weight=v;render()},
  viewCam(v){Object.assign(motion,defaultCam(),({a:{yaw:-Math.PI/2,pitch:0},b:{yaw:0,pitch:0},c:{yaw:0,pitch:Math.PI/2}})[v]||{});motion.redraw=true},
  matchQ(){
    const {p,m}=getMode(),r=Crystal.period(p.q)
    if(r.includes(null)||r.reduce((a,b)=>a*b,1)*m.structure.xyz.length>1728)throw Error('相容超胞过大或周期未确定，当前仅可查看局部形变')
    motion.selected=[];motion.rep=r;render()
  },
  compareMode(){
    const {m,p,mode,u}=getMode()
    motion.compare=motion.compare?null:{s:m.structure,u,q:p.q,f:mode.f,name:nameOf(m.task)+' / q'+p.index+' · #'+(state.branch+1)}
    render()
  },
  negative(){
    const m=DB.modes[state.modeIndex],all=m.points.flatMap((p,i)=>p.modes.flatMap((b,j)=>b.f<0?[[i,j]]:[]))
    if(!all.length)throw Error('本组没有负频率')
    const next=all.find(([i,j])=>i>state.q||i===state.q&&j>state.branch)||all[0]
    setMode(state.modeIndex,...next)
  }
})
views.modes=()=>{
  const list=DB.modes
  state.modeIndex=defaultIndex(list,state.modeIndex)
  if(state.modeIndex==null){$('#content').innerHTML=header('声子振动','查看原始位移与插值振型')+importEmpty('暂无可核对的振型');return}
  state.q??=0;state.branch??=0
  const {i,m,p,mode,u,model}=getMode(),f=mode.f,s=m.structure
  const negative=m.points.reduce((n,q)=>n+q.modes.filter(b=>b.f<0).length,0)
  const deg=p.modes.flatMap((b,j)=>j!==state.branch&&Math.abs(f-b.f)<=1e-4&&Math.sign(f)===Math.sign(b.f)?[[j,modeLabel(b.f,j)]]:[])
  const id='q'+p.index+' / ν'+(state.branch+1),cmp=motion.compare
  const modeTools=flow(btn('图片','saveMode','png','tiny','down'),btn('视频','saveMode','clip','tiny'),btn(cmp?'取消对照':'固定对照','compareMode','','tiny','diff'))
  const repOptions=[[1,1,1],[2,2,2],[3,3,3],[4,4,4],motion.rep].filter(r=>r[0]*r[1]*r[2]*s.xyz.length<=1728)
  const timeTools=flow(btn(motion.playing?'暂停':'播放','play','','primary',motion.playing?'pause':'play'),
    btn('复位','viewCam','reset','','reset'),...['a','b','c'].map((v,i)=>btn('xyz'[i].toUpperCase(),'viewCam',v,'tiny')),
    '<span class="spacer"></span>',toggle('箭头','arrows'),toggle('近邻','bonds'),toggle('标记','labels'))
  const canvas='<div class="scene'+(cmp?' double':'')+'"><canvas id="crystal" aria-label="可旋转的声子振动三维模型"></canvas>'+
    (cmp?'<canvas id="compared" aria-label="固定对照振型"></canvas>':'')+'</div>'
  const controls=panel('振动设置',
    slider('amp','幅度',motion.amp,0,.8,.01,' Å')+slider('hz','演示速度',motion.hz,.1,2,.05,' Hz')+
    slider('phase','相位',Math.round(motion.phase*180/Math.PI)%360,0,359,1,'°')+
    flow(select('repeat',uniq(repOptions.map(r=>r.join('×'))).map(v=>[v,v]),motion.rep.join('×'),'超胞'),btn('匹配 q 周期','matchQ'))+
    (deg.length?'<details '+(motion.secondary!=null?'open':'')+'><summary>近简并模式试混</summary>'+
      select('secondary',[['','单一模式'],...deg],motion.secondary??'','第二模式')+
      (motion.secondary!=null?slider('mix','混合角',motion.angle,0,90,1,'°')+slider('shift','相对相位',motion.shift,0,360,5,'°'):'')+
      '<p class="small">先按质量归一。0.0001 THz 内仅供试混，单个基矢的元素占比可能随基底改变。</p></details>':''),
    tag(f<0?'虚频':f===0?'零频':'实频',f<0?'bad':'good'))
  const figure=panel(m.kind+' · '+id,canvas+timeTools+'<p class="note" id="measure">拖动旋转，滚轮缩放。点选最多三个原子可测瞬时距离和夹角。</p>',modeTools,'crystal-card')
  const data=modePlot(m,i)
  const prompt=f<0?'负值代表虚频。动画往返展示形变方向，没有实际周期。':'动画速度是演示设定，与 THz 频率无关。'
  const detail=tip(prompt+' 幅度按最大复位移范数缩放，箭头另放大。近邻线只作空间参考。'+(model.atoms.length>520?'大超胞隐藏近邻线与箭头。':''),f<0)
  const pick=flow(select('mode-set',list.flatMap((a,k)=>scope(a)?[[k,nameOf(a.task)+' / '+a.name]]:[]),i,'数据集','grow'),
    select('q-select',m.points.map((a,k)=>[k,'q'+a.index+'　'+vectorText(a.q)]),state.q,'q 点 · 倒格分数坐标'),
    select('mode-select',p.modes.map((b,j)=>[j,modeLabel(b.f,j)]),state.branch,'模式'),
    btn('下个虚频 · '+negative,'negative','','danger','wave'))
  $('#content').innerHTML=header('声子振动','三维查看原子位移与元素贡献。DFPT 网格与插值路径分开。',tag(fmt(f*33.3564095,6)+' cm⁻¹',f<0?'bad':'good'))+
    '<div class="toolbar">'+pick+'</div><div class="mode-layout">'+figure+'<div class="stack">'+controls+participation(s,u)+'</div></div>'+
    (cmp?panel('对照 · '+cmp.name,table(['元素','当前位移²','对照位移²'],Crystal.weights(s,u).groups.map(g=>[esc(g.name),fmt(g.d)+'%',fmt(Crystal.weights(cmp.s,cmp.u).groups.find(x=>x.name===g.name)?.d)+'%']))+tip('对照固定为原胞，与左侧同步旋转和相位。比较前核对结构、q 点和简并子空间。')):'')+
    panel(m.kind==='插值 flvec'?'色散与振型':'原始网格频率','<div id="mode-plot"></div><p class="note">'+esc(data.note)+'</p>'+detail+
      lineage({...m,refs:m.refs||[p.source]}),chartTools('mode-plot'))+
    panel('导出候选形变',flow(btn('正向 XYZ','saveMode','plus'),btn('反向 XYZ','saveMode','minus'),btn('位移、参数与来源','saveMode','json','','graph'))+
      '<p class="note">以当前相位和超胞生成候选坐标。先暂停并核对振幅、短接触与原始结构。只在 q 与超胞相容时可导出，不自动调用任何计算程序。</p>')
  const box=crystalView($('#crystal'),model,nameOf(m.task)+' / '+id,f,$('#measure'))
  const other=cmp?crystalView($('#compared'),Crystal.scene(cmp.s,cmp.u,cmp.q,[1,1,1]),'对照 · '+cmp.name,cmp.f):null
  mountPlot('mode-plot',data,{height:330,highlight:[state.q,state.branch],onSelect:(a,b)=>setMode(i,a,b)})
  bind('mode-set','change',v=>setMode(+v,0,0))
  bind('q-select','change',v=>setMode(i,+v,state.branch))
  bind('mode-select','change',v=>setMode(i,state.q,+v))
  bind('repeat','change',v=>{motion.rep=v.split('×').map(Number);motion.selected=[];render()})
  bind('secondary','change',v=>{motion.secondary=v===''?null:+v;render()})
  for(const [key,target] of [['mix','angle'],['shift','shift']]){
    bind(key,'input',v=>$('#'+key+'-v').value=v+'°')
    bind(key,'change',v=>{motion[target]=+v;render()})
  }
  for(const key of ['arrows','bonds','labels'])bind('show-'+key,'change',(v,e)=>{motion[key]=e.target.checked;motion.redraw=true})
  for(const [key,unit] of [['amp',' Å'],['hz',' Hz'],['phase','°']])bind(key,'input',v=>{
    if(key==='phase'){motion.playing=false;motion.phase=v*Math.PI/180;syncPlay()}else motion[key]=+v
    $('#'+key+'-v').value=v+unit;motion.redraw=true
  })
  let last=performance.now(),handle=0
  const tick=now=>{
    if(motion.playing)motion.phase=(motion.phase+Math.min(.1,(now-last)/1000)*Math.PI*2*motion.hz)%(Math.PI*2)
    last=now
    if(motion.playing){
      $('#phase').value=Math.floor(motion.phase*180/Math.PI);$('#phase-v').value=$('#phase').value+'°'
    }
    box.draw(motion.phase,motion.redraw);other?.draw(motion.phase,motion.redraw)
    motion.redraw=false;handle=requestAnimationFrame(tick)
  }
  handle=requestAnimationFrame(tick)
  disposePage=()=>{
    cancelAnimationFrame(handle);box.dispose();other?.dispose()
    const r=motion.recording
    if(r){r.cancelled=true;if(r.state==='recording')r.stop()}
  }
}
