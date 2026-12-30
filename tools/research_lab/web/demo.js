/* Loaded only in the synthetic demo. No local directory or upload controls. */
const demoRoutes = [
  ['transport', '输运与 ZT', 'Transport', 'stack'],
  ['scans', '收敛分析', 'Convergence', 'wave'],
  ['modes', '声子振动', 'Phonons', 'atom'],
  ['charts', '科研图谱', 'Charts', 'chart']
]
const demoRepository = 'https://github.com/dkren821/thermoelectric-workbench'
const demoPage = key => demoRoutes.some(row => row[0] === key) ? key : 'transport'
const firstDemoPage = demoPage(location.hash.slice(1))
const renderLab = render
render = function renderSynthetic() {
  state.page = demoPage(state.page)
  state.demo = true
  renderLab()
}
renderNav = function demoNavigation() {
  $('#rail').innerHTML = '<div class="brand"><div class="logo">' + icon('atom', 30) +
    '</div><div>热电研究台<small>THERMO LAB</small></div></div><nav><h6>合成示例 · DEMO</h6>' +
    demoRoutes.map(([id, cn, en, glyph]) =>
      '<button data-act="go" data-id="' + id + '" class="' + (state.page === id ? 'chosen' : '') + '">' +
      icon(glyph, 20) + '<span>' + cn + '<small>' + en + '</small></span></button>').join('') +
    '</nav><div class="rail-footer"><b>Thermoelectric Workbench</b><span>浏览器内运行 · 无集群连接</span></div>'
  $('#topbar').innerHTML =
    '<button aria-label="导航" id="nav-open" data-act="menu">' + icon('menu', 20) + '</button>' +
    '<strong class="demo-label">合成数据 <span>· Synthetic demo</span></strong>' +
    '<span class="spacer"></span>' + btn('说明', 'help', '', 'quiet', 'info') +
    '<a class="btn primary" href="' + demoRepository + '" target="_blank" rel="noopener noreferrer">GitHub ' +
    icon('open') + '</a>'
}
actions.help = () => show('热电研究台 · Synthetic demo',
  '<h3>先试一条曲线</h3><p>“输运与 ZT”中选择温度为横轴，切换方向与指标。再到“收敛分析”输入绝对容差 2，点“评估”，比较各档读数。</p>' +
  '<h3>查看原子振动</h3><p>在“声子振动”中拖动旋转，用滚轮缩放。速度和振幅只控制显示。所有结构、频率和数值均为合成示例。</p>' +
  '<h3>Use your own data locally</h3><p>This demo uses synthetic inputs. No uploads or cluster access. Run the offline edition for local files, job records and comparisons.</p>' +
  '<p><a href="' + demoRepository + '/blob/main/README.zh-CN.md" target="_blank" rel="noopener noreferrer">下载与本地使用说明</a></p>')
motion.rep = [2, 2, 2]
motion.labels = false
state.page = 'transport'
startLab()
$('#files').remove()
actions.sample()
$('#toast').classList.remove('on')
if (firstDemoPage !== state.page) go(firstDemoPage)
