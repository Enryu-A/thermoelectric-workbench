/* Read-only jobs. Local snapshots have no live endpoint. No persistent browser storage. */
;(() => {
  const labels = {queued:'排队中', running:'运行中', completed:'已结束', failed:'失败', cancelled:'已取消', unknown:'未知'}
  const colors = {running:'good', failed:'bad', queued:'warn', cancelled:'warn'}
  const marks = {'scf-marker':'SCF 收敛标记', 'ionic-marker':'离子停止标记', 'ibte-marker':'IBTE 局部声明',
    'check-error':'发现报错', unknown:'收敛待核'}
  const live = !!DB.liveJobs && location.protocol === 'http:' && location.hostname === '127.0.0.1'
  const cli = DB.privateFlow ? 'python tools/workbench_flow.py' : 'python tools/flow.py'
  const profile = DB.privateFlow ? '../pbs.local.json' : '../station.local.json'
  let data = null, busy = false, error = '', filter = '', term = '', seconds = DB.liveJobs?.interval || 0
  let timer, controller, generation = 0
  const when = s => s ? String(s).replace('T',' ').replace('+00:00',' UTC') : '—'
  const field = v => esc(v || '—')
  const known = (obj,key) => Object.hasOwn(obj,key) ? obj[key] : ''
  const visible = () => state.page === 'jobs' && $('#queue-table')
  function validate(snapshot) {
    if (snapshot?.format !== 'teflow/jobs-1' || !Array.isArray(snapshot.jobs) || snapshot.jobs.length > 10000 ||
       !Array.isArray(snapshot.notes) || !snapshot.jobs.every(j => typeof j?.id === 'string' &&
       Object.hasOwn(labels,j.state) && (!j.log || (Array.isArray(j.log.tail) && Array.isArray(j.log.errors))))) {
      throw Error('需要 flow.py snapshot 导出的 teflow/jobs-1 JSON 文件')
    }
    return snapshot
  }
  function outcome(j) {
    const x = j.log
    if (!x) return muted('未读取日志')
    if (x.errors.length) return tag('有报错','bad')
    return field(x.end_marker ? '有收尾标记' : '未见收尾') + '<br>' + muted(known(marks,x.convergence) || '待核')
  }
  function steps(x) {
    const p = x?.progress
    if (p && Number.isInteger(p.completed) && p.completed >= 0 && Number.isInteger(p.total) &&
        p.total > 0 && p.completed <= p.total) return '已完成 ' + p.completed + ' / ' + p.total
    return x?.last_step || '—'
  }
  function paint() {
    if (!visible()) return
    const notice = $('#queue-notice')
    notice.innerHTML = (error ? tip(error + (data ? '。保留上次结果，数据可能已过期。' : ''), true) : '') +
      (data?.notes || []).map(s => tip(s,true)).join('')
    $('#queue-stamp').textContent = busy ? '正在查询…' : data ?
      (data.synthetic ? '合成示例 · ' : '') + data.scheduler + ' · ' + when(data.created) :
      (live ? '尚未查询' : '离线模式')
    const refresh = $('[data-act="queueRefresh"]')
    if (refresh) refresh.disabled = busy
    const where = $('#queue-table')
    if (!data) {
      where.innerHTML = live ? empty(busy ? '正在读取调度状态' : '等待只读查询','可手动刷新，或选择自动刷新间隔。') :
        panel('连接本机查询服务',
          '<p>在项目根目录运行以下命令，打开终端给出的本机地址。配置文件仅由 Python 读取。</p>'+
          (DB.privateFlow ? tip('先生成 site-profile 并核对访问授权、VPN 和服务器别名。外部登录由本站工具负责。') :
            tip('先复制 config/pbs.example.json 到仓库外的 ../station.local.json，按本站情况填写。Slurm 可改用对应示例。'))+
          '<pre class="te-command">'+esc(cli + ' serve --config ' + profile + ' --open')+'</pre>'+
          '<p>也可在有调度命令的环境中生成快照，再用上方按钮导入。日志和工作目录可能包含私有信息。</p>'+
          '<pre class="te-command">'+esc(cli + ' snapshot --config ' + profile + ' ../current.jobs.json')+'</pre>')
      return
    }
    const items = data.jobs.map((j,i)=>({j,i})).filter(({j}) => (!filter || j.state===filter) &&
      [j.name,j.id,j.workdir,j.stage,j.raw].join(' ').toLowerCase().includes(term.toLowerCase()))
    const summary = Object.entries(labels).map(([k,v]) => {
      const n = data.jobs.filter(j=>j.state===k).length
      return n ? btn(v+' '+n,'queueState',k,'tiny'+(filter===k?' primary':'')) : ''
    }).join('')
    where.innerHTML = '<div class="flow">'+btn('全部 '+data.jobs.length,'queueState','','tiny'+(!filter?' primary':''))+summary+'</div>'+
      (items.length ? table(['作业 ID / 名称','调度状态','阶段','程序证据','进度或末次记录','用时','提交时间','资源','工作目录'],
        items.map(({j,i})=>[
          btn(j.id,'queueDetail',i,'link')+'<br>'+field(j.name),tag(labels[j.state],known(colors,j.state))+
            '<br>'+muted(j.raw),field(j.stage || j.log?.engine),outcome(j),
          '<span title="'+esc(steps(j.log))+'">'+esc(short(steps(j.log),38))+'</span>',
          field(j.elapsed),field(when(j.submitted)),field(j.resources),
          '<span class="te-dir">'+field(j.workdir)+'</span>']), 'te-table') :
        empty(data.jobs.length?'没有匹配的作业':'当前查询未返回记录','缺少记录时请回查作业回执和历史记账。'))
  }
  function schedule() {
    clearTimeout(timer)
    if (visible() && live && seconds) timer = setTimeout(refresh,seconds*1000)
  }
  async function refresh() {
    if (!visible() || !live || busy) return
    const gen = generation
    controller = new AbortController()
    busy = true
    paint()
    try {
      const response = await fetch('jobs',{method:'POST',headers:{'X-Workbench-Read':'jobs'},
        signal:controller.signal,cache:'no-store',redirect:'error',credentials:'omit'})
      if (!response.ok) throw Error([409,429].includes(response.status)?'请求过快，请稍后再试':'查询失败，请核对服务、站点命令和账号权限')
      const next = validate(await response.json())
      if (gen === generation) {data=next;error=''}
    } catch (err) {
      if (gen===generation) error=err.message
    } finally {
      if (gen===generation) {busy=false;paint();schedule()}
    }
  }
  actions.queueRefresh = refresh
  actions.queueFile = () => $('#queue-file').click()
  actions.queueState = id => { filter=id;paint() }
  actions.queueExport = () => data ? exportJSON('workbench.jobs',data) : toast('暂时没有可导出的状态')
  actions.queueDetail = id => {
    const j = data.jobs[+id], x = j.log
    show(j.id+' · '+(j.name||'未命名'),'<p>'+esc(when(data.created))+' · '+esc(j.stage || x?.engine || '阶段待核')+'</p>'+
      table(['调度状态','退出码','程序证据','已完成步骤或最近记录'],[[field(labels[j.state]),field(j.exit_code),outcome(j),field(steps(x))]])+
      '<p>工作目录　'+field(j.workdir)+'</p><p>资源　'+field(j.resources)+'</p>'+
      (x?.errors.length ? tip(x.errors.join(' · '),true) : '')+
      (x?.tail.length ? '<h3>日志末尾</h3><pre class="te-log">'+esc(x.tail.join('\n'))+'</pre>' :
        tip('未读取到日志。请在本地配置的 jobs 中为该作业指定 stage 和 log。'))+
      tip('末段只展示可见证据。请以完整的本轮输出核查数值收敛、参数适用性和文件完整性。'))
  }
  views.jobs = () => {
    const rates = [...new Set([0,15,30,60,120,300,seconds])].sort((a,b)=>a-b)
    const tools = live ? flow(select('queue-rate',rates.map(x=>[x,x ? x+' 秒' : '关闭']),seconds,'自动刷新'),
      btn('立即刷新','queueRefresh','','primary','reset'),btn('导出快照','queueExport','','','down')) :
      btn('导入作业快照','queueFile','','primary','upload')
    $('#content').innerHTML = header('作业查询',live?'本机服务只读查询 · 不提交、不取消作业':'导入独立快照或启动本机只读服务',tools)+
      '<input type="file" id="queue-file" accept=".json" hidden>'+
      '<section class="panel"><div class="panel-title"><h3 id="queue-stamp" aria-live="polite"></h3>'+
      '<input type="search" aria-label="搜索作业" id="queue-search" placeholder="搜索作业、阶段或目录" value="'+esc(term)+'"></div>'+
      '<div id="queue-notice" role="status"></div><div id="queue-table"></div></section>'+
      tip('调度结束只表示作业终止。点击作业 ID 查看日志和退出码，计算是否收敛需单独核查。')
    bind('queue-search','input',v=>{term=v;paint()})
    bind('queue-rate','change',v=>{seconds=Number(v);schedule()})
    bind('queue-file','change',async(_,e)=>{
      const file=e.target.files[0]
      e.target.value=''
      if(!file)return
      try {
        if(file.size>16*1024*1024)throw Error('快照超过 16 MiB，请减少日志行数')
        data=validate(JSON.parse((await file.text()).replace(/^\uFEFF/,'')))
        filter='';term='';error=''
        if (visible()) $('#queue-search').value=''
      } catch (err){error=err.message}
      paint()
    })
    if (!data && DB.jobSnapshot) {
      try {data=validate(DB.jobSnapshot)} catch (err) {error=err.message}
    }
    disposePage = () => {generation++;clearTimeout(timer);controller?.abort();busy=false}
    paint()
    if(live) refresh()
  }
})()
