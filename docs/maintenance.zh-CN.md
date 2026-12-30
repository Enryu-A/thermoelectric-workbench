# 公共和私人版本的长期维护

[English](maintenance.md) · [计算教程](workflow.zh-CN.md) · [安全说明](../SECURITY.md) · [来源与许可](../THIRD_PARTY_NOTICES.md)

## 公共实现与站点适配

公共代码、私人适配器、运行目录和科研档案分别存放。公共目录维护 27 阶段定义、输入检查、转换、绘图、合成样例和只读调度接口。私人目录维护可信公共版本的位置、站点资源策略、核准程序、环境、传输方式、凭据、台账、研究数据与验收规则。公共工具无需搜索或导入私人仓库。

普通用户只需将示例配置复制到私人目录，并用 `python /path/to/checkout/tools/flow.py prepare ... --config /path/to/station.local.json` 指定卡片、配置和输出。站点可以用薄适配器按本机配置调用相同命令。原有的预检、登记、提交和传输约定照常执行。站点规则不进入公共计算代码。

| 共用接口 | 适配要求 |
| --- | --- |
| `flow.py catalog` → `teflow/catalog-1` | 加载阶段页前核对每个阶段名、程序、输入名、必填项及固定项 |
| `jobkit.py` 和 `flow.py prepare` | 两者共用输入生成。站点调度字段单独提供，生成后逐字节比对科学输入 |
| `teflow/run-1`、`params.json` 和 SHA-256 清单 | 每次尝试独立保存。用 `record` 归档后继续保留原始输出和版本 |
| `teflow/jobs-1` | 单独导入查询快照或启动本机只读服务，保留未知状态，分别核实退出与收敛 |

使用支持 `TE_WORKBENCH_HOME` 的私人适配器时，可用这个环境变量选择可信公共目录。公共命令不依赖此变量。私人安装可保留原入口，在公共目录缺失或阶段定义不匹配时继续使用原离线查看功能。不要执行来源不明的工作目录中的代码。

## 公共修复进入私人版

1. 查看上游提交、Issues 和待合入修改。在另一目录选取已审核版本。保留当前可用版本及私人配置。
2. 在新目录运行下列检查，对照原有契约核实阶段定义。用合成卡片与本地快照演练。涉及生成器、默认参数、单位和依赖变化时，重点核对相关输入或分析。
3. 只切换私人适配器指向的公共目录。把所用版本与未提交差异记入私人台账。回退时恢复旧指向。保留历史输入输出原件。

~~~sh
python tools/flow.py plan epw-ibte
python tools/flow.py doctor --config config/local.example.json
python tools/replay.py ../upgrade-check
python -B -X utf8 -m unittest discover -s tests -p "test_flow*.py"
node --test tests/test_research_web.cjs
~~~

## 私人通用功能进入公共版

基于公共主线另建开发分支，仅迁入可复用的最小逻辑和合成反例。手动选择文件与差异，避免复制私有项目、历史、路径、机器信息、账户凭据、组内规则和未公开数据。把环境假设改成独立配置。第三方改造保留作者、许可证和公开来源。来源尚不明确的脚本留在本地，可根据公开格式独立编写兼容读取器。

审核确切差异和未跟踪文件。忽略规则只能辅助保护。对生成的网页、截图、样例与压缩包分别核对内容，运行受影响的入口与单位回归。公开演示固定用 `python -B -I -S -X utf8 tools/build_demo.py ../demo-candidate.html` 从合成夹具生成，复核后再替换仓库页面。请勿发布 `research.py`、`replay.py` 或 `snapshot` 产生的私人文件。

阶段变化时同步修改[阶段定义](../.dsh/skills/thermoelectric/templates/stages.json)和[分支说明](../tools/teflow/stages.json)。用 `python tools/stage_guide.py ../stages.md` 及 `python tools/stage_guide.py ../stages.zh-CN.md --zh` 在新路径生成手册，比较差异后更新两种语言。[测试](../tests/README.md)核对一致性。

## 科学修复的历史影响

[PR #1](https://github.com/dkren821/thermoelectric-workbench/pull/1) 涉及浓度的十进制等价性与 DOS 能量单位。混用 m⁻³、cm⁻³ 的重复点和合并结果，以及能量单位不明确的 DOS 图，需要按原始证据回查。保留旧导出，只在获准的副本上重新生成。晶格输运分别核实 CONV、RTA 和小晶粒系数，检查温度和迭代上限。分模态贡献按温度与独立 RTA 张量对角元对账。合成回放不能证明真实材料满足这些条件。
