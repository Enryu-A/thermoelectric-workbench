/* Stage names and input fields come from the same definitions as flow.py. */
;(() => {
  const stages = DB.workflow
  let current = 'scf'
  actions.flowPick = key => {
    if (!Object.hasOwn(stages,key)) return
    current=key
    const s=stages[current]
    $$('.te-list button').forEach(b=>b.setAttribute('aria-current',b.dataset.id===key?'step':'false'))
    const next=Object.keys(stages).filter(k=>stages[k].needs.includes(key))
    const links=keys=>keys.map(k=>btn(k,'flowPick',k,'chip')).join(' ')
    const command = DB.privateFlow ? 'python tools/workbench_flow.py' : 'python tools/flow.py'
    const prefix = '../'
    const root = DB.privateFlow ? '../workbench-runs' : '../runs'
    const lines = [command+' example '+key+' '+prefix+key+'.json',
      command+' prepare '+prefix+key+'.json --name '+key+'-trial --root '+root,
      command+' inspect '+key+' '+root+'/'+key+'-trial/'+(key==='shengbte'?'BTE.KappaTensorVsT_CONV --maxiter MAXITER':key.startsWith('vasp-')?'OUTCAR':'run.log')]
    $('#stage-detail').innerHTML=panel(s.zh+' · '+s.en,
      '<dl><dt>典型上游</dt><dd>'+(links(s.needs)||'已核实的结构与参数')+'</dd>'+
      '<dt>所需输入</dt><dd>'+esc(s.input_zh)+'</dd><dt>运行程序</dt><dd><code>'+esc(s.exe)+' · '+esc(s.input)+'</code></dd>'+
      '<dt>预期产物</dt><dd>'+esc(s.output_zh)+'</dd><dt>人工核查</dt><dd>'+esc(s.check_zh)+'。'+esc(s.note_zh)+'</dd>'+
      '<dt>可接续阶段</dt><dd>'+(links(next)||'分析结果并核对来源')+'</dd></dl>'+
      '<details><summary>必填参数与固定值</summary><p>'+s.required.map(k=>'<code>'+esc(k)+'</code>').join(' · ')+
      '</p><code>'+esc(JSON.stringify(s.fixed))+'</code></details>'+
      '<h3>命令示例</h3><pre class="te-command">'+esc(lines.join('\n'))+'</pre>'+
      tip('示例参数和摘要为占位值。按材料修改卡片，核实依赖并用 bind 记录摘要。prepare 只准备目录。请在运行后给 inspect 指定实际文件。'),
      btn('下载空白卡片','flowDownload',key,'primary','down'))
  }
  actions.flowDownload = key => exportJSON(key,stages[key].card)
  views.workflow = () => {
    $('#content').innerHTML=header('计算流程','选择阶段，查看默认依赖和待核查项。可用兼容的外部结果替代上游。',btn('作业查询','go','jobs','','monitor'))+
      '<div class="te-step"><nav class="panel te-list" aria-label="计算阶段">'+Object.entries(stages).map(([k,s])=>
        '<button data-act="flowPick" data-id="'+esc(k)+'">'+esc(s.zh)+'<small>'+esc(k)+'</small></button>').join('')+
      '</nav><div id="stage-detail" aria-live="polite"></div></div>'
    actions.flowPick(current)
    $('.te-list [aria-current=step]')?.scrollIntoView({block:'nearest'})
  }
})()
