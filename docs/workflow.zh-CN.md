# 从结构到热电性能的计算教程

[English](workflow.md) · [快速入门](../README.zh-CN.md) · [27 个阶段逐项操作](stages.zh-CN.md) · [作业查询](monitor.zh-CN.md) · [图表操作](guide.zh-CN.md)

第一次用请先做第 2 节，无需集群。计划真实计算时，先确定要解释的物性和误差容限，再按第 3 节选路线。每一阶段的必填字段、固定值、上游实物、命令、预期输出和失败判据都列在[阶段手册](stages.zh-CN.md)。阶段可以分支或从已经验证的外部结果接续。

本机调用求解器的完整命令、实测值及接续方法见[铝和硅算例](real.zh-CN.md)。

专用 NSCF、PH 微扰整理和 EPW 失败现场见 [QE 到 EPW 的文件交接](epw.zh-CN.md)。

## 1. 安装与目录

用 Python 3.10+。下面命令在项目根目录执行。将 `python` 换成你的虚拟环境解释器即可。命令中的 `../` 指仓库的上一级，请在自己的工作位置使用**未占用的新名字**。已有文件不会作为新结果覆盖。

| 系统 | 建立环境 | 激活 |
| --- | --- | --- |
| Windows PowerShell | `py -3 -m venv .venv` | `.\.venv\Scripts\Activate.ps1`。若策略限制，可直接用 `.\.venv\Scripts\python.exe` |
| Linux / WSL | `python3 -m venv .venv` | `. .venv/bin/activate` |

~~~sh
python -m pip install -r requirements.txt
python tools/flow.py plan
python tools/flow.py doctor --config config/local.example.json
~~~

基本卡片、离线网页和查询服务使用标准库。结构和数值后处理需要 NumPy，部分脚本绘图需要 Matplotlib，读 Phonopy 的 YAML 需要 PyYAML。无网服务器可在相同系统和 Python 版本下用 `python -m pip download -r requirements.txt -d ../wheels` 准备离线包，按站点规则传输，用 `python -m pip install --no-index --find-links ../wheels -r requirements.txt` 安装。`doctor` 只查本机命令路径。未选路线的程序可以缺失。

| 位置 | 内容 |
| --- | --- |
| `tools/flow.py`、`tools/teflow/` | 命令、配置、阶段依赖、运行脚本、证据及监控 |
| `tools/jobkit.py`、`tools/_inputs.py` | 原有输入引擎和清单格式，可继续使用原入口 |
| `tools/research.py`、`tools/research_lab/` | 归档、曲线、声子振型、输运和 HTML 生成 |
| `.dsh/skills/` | [按问题查阅](skills.md)的计算说明、模板和后处理代码。无需安装特定聊天客户端 |
| `config/`、`examples/`、`docs/`、`tests/` | 通用配置、合成数据和结构样例、教程、回归用例 |

## 2. 十分钟内能核对的离线算例

~~~sh
python tools/replay.py ../te-demo --open
~~~

这一步调用项目的结构读取、输入生成、日志解析、计算记录、调度器响应解析及作图代码。没有启动求解器。`examples/mini/cell.vasp` 中的双原子晶胞、能量、力学及输运量均为演练数据，配套声子 XML 也仅用于演示。**不能当成这种化合物的性质**。

1. 查看 `../te-demo/cutoff/point-001/scf.in`。三个点的波函数截断能为 35、40、45 Ry。`run.log` 的合成总能依次为 −10、−10.005、−10.0052 Ry。比较末两档得到 0.0002 Ry/胞，折合约 1.36 meV/原子。最后一步变小不足以证明整个区间收敛。
2. 在 `workbench.html` 中进入“参数对比”，选择两个尝试，比较卡片、实际输入和输出回显的 `ecutwfc`。在“作业查询”切换队列状态。数据来自已冻结的示例快照。
3. 选 500 K 中间浓度点。载流子数绝对值 0.001/胞除以晶胞体积 55.30964718756183 Å³，再乘 10²⁴，得到约 1.8080×10¹⁹ cm⁻³。用 S = −200 µV/K 和 σ = 10⁵ S/m，算得 PF = 0.004 W/(m·K²)。κₑ = 0.8、κₗ = 1.2 W/(m·K)，故 ZT = 0.004×500/(0.8+1.2) = 1。[网页演示](guide.zh-CN.md)用另一晶胞归一化，示例浓度不同。
4. 在 `analysis/` 查看表格，`archive/` 查看输入及解析记录，`evidence.json` 对照来源与 SHA-256。文件时间和路径可能变化，应复核固定数值与来源。摘要一致只能说明字节一致。

## 3. 选择路线并准备软件

| 目标 | 推荐起点与交接 | 需要研究者决定 |
| --- | --- | --- |
| 稳定结构与电子结构 | 收敛测试 → relax 或 vc-relax → 静态 scf → bands + bands-pp 或 nscf + dos / projwfc。也可选相应 vasp 阶段 | 交换关联、磁序、SOC、占据、赝势、带隙和费米能参考 |
| 动力学稳定性 | scf → ph → q2r → matdyn，或 VASP 位移力 → Phonopy | q 网格、超胞、极性修正、声学求和规则及虚频来源 |
| 电声耦合及迁移率 | scf → epw-nscf 与 ph 两支 → epw-coarse → epw-serta 或 epw-ibte | Wannier 投影与窗口、能带复现、温度、载流子符号及浓度、细网格和展宽 |
| 晶格热导 | vasp-ifc2、vasp-ifc3，极性材料另需 vasp-born → 外部整理 IFC → shengbte | 超胞、三阶邻居截断、原子次序、网格和迭代收敛 |
| 热电优值 | 致密网格能带 → 外部输运求解器 → 匹配的 τ、κₗ → 同条件的 PF 和 ZT | 散射模型、张量方向、开路口径和适用区间 |

- **QE、EPW**　在 Linux 或站点软件模块中选用相互兼容的 MPI、数学库、QE、EPW 与 Wannier90 构建。确认 `pw.x`、`ph.x`、`q2r.x`、`matdyn.x`、`bands.x`、`dos.x`、`projwfc.x` 和所需 `epw.x` 可由计算节点调用。记录版本、编译选项和赝势来源。按[PW 输入说明](https://www.quantum-espresso.org/Doc/INPUT_PW.html)、[PH 输入说明](https://www.quantum-espresso.org/Doc/INPUT_PH.html)及 [EPW 变量表](https://docs.epw-code.org/doc/Inputs.html)核实安装版本。
- **VASP**　从授权安装取得可运行的程序与 POTCAR，按 POSCAR 元素顺序准备。`vasp_std` 可映射到站点核准的包装程序。核实自旋、SOC、版本及并行实现，对照 [POSCAR](https://vasp.at/wiki/POSCAR)、[EIGENVAL](https://www.vasp.at/wiki/index.php/EIGENVAL) 和 [DOSCAR](https://www.vasp.at/wiki/index.php/DOSCAR)。不公开势文件。
- **声子及热导**　根据需要另装 [Phonopy](https://phonopy.github.io/phonopy/output-files.html)、第三阶力常数工具和 [ShengBTE](https://www.shengbte.org/documentation)。用匹配的 MPI 与库构建或选择可用模块，确认二、三阶力常数格式、单位和坐标系。外部工具负责生成位移、拟合与求解。仅转换 `band.yaml` 时不必安装完整 Phonopy。
- **跨机器**　Windows 可生成输入、查作业和画图。执行脚本要求 Bash 与 `sha256sum`，建议在 Linux / WSL、获准计算节点执行。目标机器需能读写独立工作目录。传输时保留 LF 和文件名大小写。实际发布前再验证具体版本组合。

## 4. 从已知结构到新的计算目录

以 [Si 的结构和参数卡](../examples/si) 说明真实计算前的操作。这里的晶格、截断能和网格只作起点，未运行真实求解器。准备好私有目录 `../assets/pseudo/Si.upf` 中的授权赝势。先核对价电子、相对论处理、交换关联和建议截断能。

~~~sh
python tools/flow.py plan scf
python tools/flow.py structure examples/si/scf.json examples/si/Si.vasp ../si-cell.json
python tools/flow.py bind ../si-cell.json ../assets ../si-bound.json
python tools/flow.py prepare ../si-bound.json --config config/local.example.json --root ../runs --name si-scf --assets ../assets
python tools/flow.py post check_qe_input ../runs/si-scf/scf.in --upf-dir ../runs/si-scf/pseudo
~~~

`structure` 接受 VASP 5 元素行、单一正比例因子和 Direct 分数坐标。晶格按行且单位为 Å。须核实物种和坐标的顺序，保留质量与赝势映射。其他格式先用可信结构工具转换，另查空间群、原胞变换、占位无序和约束。可用 `python tools/flow.py post materials --help` 查结构、Born 和带边转换。

- `card STAGE FILE` 给出空字段，`example STAGE FILE` 生成合成卡。将后者所有虚构物种、网格、结构、能带数和上游清单替换为真实值。卡片与工作台下载入口共用格式，零摘要只支持离线演练。
- `assets` 各键为运行目录相对文件名。`bind` 对列明的文件计算摘要，可加 `--include CHGCAR`、`--tree out/si.save` 递归收录指定目录的普通文件。仅放入该阶段所需数据，避免符号链接及旧输出。已有非零摘要发生变化时先查来源，再建新卡。`--assets` 在准备时将实物核实后复制到每个新目录，按扫描点数预留存储。对大波函数可只准备清单，再在目标机按清单部署文件。
- `prepare` 写出实际输入、`params.json`、`run.json`、摘要和 `run.sh`。没有 `--assets` 时必须另备清单中的依赖。就算摘要全匹配，也要确认上游计算确实对应当前结构、精度、版本及物理模型。

如有按本工具准备的 QE 优化目录，确认末轮电子和离子收敛、力、应力及原子顺序后，可提取最终结构再接静态计算。固定晶胞取原卡的晶格，变胞优化取最后完整坐标块中的晶格。支持显式 Å、bohr 和分数坐标。遇到 alat、受约束原子或需要重新排序时请手工核实，保留原始约束。

~~~sh
python tools/flow.py relaxed ../runs/opt ../final.vasp --verified-geometry
python tools/flow.py structure examples/si/scf.json ../final.vasp ../final-scf.json
~~~

### 生成 VASP 结构与 k 点

从符合上述格式的初始结构或已核实的 CONTCAR 出发，生成 POSCAR、KPOINTS 和结构摘要。规则网格用 `gamma` 或 `mp`。线模式使用倒格分数坐标，每段两个端点，`--points` 包括端点。样例路径只测试格式，请依据实际原胞和对称性另选高对称点，参见 [KPOINTS](https://vasp.at/wiki/index.php/KPOINTS)。

~~~sh
python tools/flow.py vasp-inputs examples/si/Si.vasp ../vasp-assets --mesh 6 6 6 --center gamma
python tools/flow.py vasp-inputs examples/si/Si.vasp ../path-assets --path examples/mini/path.json --points 41
~~~

在新建的 `../vasp-assets` 中自行提供获授权且顺序正确的 POTCAR，再以 `example vasp-scf` 生成卡并编辑。用同一个 `bind` 和 `prepare --assets` 准备 INCAR 与完整输入。固定电荷路径另补 CHGCAR。准备静态输入时仅允许剔除末尾空行和全零速度块，非零速度或选择性约束须另外处理。

### 配置和执行

复制 [local](../config/local.example.json)、[PBS](../config/pbs.example.json) 或 [Slurm](../config/slurm.example.json) 到仓库外的 `../station.local.json`。写好 `scheduler`、`executables`、`launcher`、`environment`、`run_root`、`queue`、`nodes`、`ranks`、`threads`、`walltime` 和 `memory_mb`，详见[字段表](monitor.zh-CN.md)。相对目录按配置文件位置解析，命令行 `--root` 相对当前目录。示例中的 `--root` 有意覆盖模板值。用多进程时需匹配 MPI 运行环境与启动器，站点 module 初始化可封装为受信任的可执行文件。不要把任何凭据放进环境配置。

~~~sh
python tools/flow.py prepare ../si-bound.json --config ../station.local.json --root ../runs --name si-test2 --assets ../assets
~~~

核对目标机环境、输入、资源、运行授权、历史回执和在队作业。工具只写候选目录。需要手工运行时，在**目标机的该计算目录中**按匹配的配置选一条命令。三种方式互斥，真实运行会消耗资源。

| 配置 | 人工操作 | 留存 |
| --- | --- | --- |
| local | `bash run.sh` | `run.started/`、`run.log`、`run.status` |
| PBS | `qsub run.sh` | 提交回执、作业号和调度输出 |
| Slurm | `sbatch run.sh` | 提交回执、作业号和调度输出 |

脚本先校验清单，启动时独占创建 `run.started`，防止重复运行。状态不明、断线或中止时先查作业，保留目录。确需重试则新建目录。`ssh_host` 仅用于[只读查询](monitor.zh-CN.md)，不负责上传、登录计算节点或提交。

## 5. 优化和收敛

先在有代表性的结构上控制误差。固定其他条件分别扫描 `ecutwfc`、`ecutrho`（Ry）、`ENCUT`（eV）、k 网格。避免在比较中暗改展宽、占据、对称性、泛函或赝势。示例仅用三个点演示过程。

~~~sh
python tools/flow.py sweep ../si-bound.json --root ../runs --name si-cut --axis ecutwfc --levels 35 40 45 --assets ../assets
~~~

每点有独立输入，逐个按上节执行。待输出稳定后再汇总。

~~~sh
mkdir ../analysis
python tools/flow.py collect ../runs/si-cut ../analysis/convergence.csv
python tools/flow.py inspect scf ../runs/si-cut/point-003/run.log --out ../si-check.json
python tools/flow.py post qe_convergence --help
~~~

`collect` 只汇总静态 QE scf 总能和 VASP vasp-scf 的 TOTEN，保留缺点与失败提示。CSV 仍是每胞原单位，先统一晶胞和原子数再用 meV/atom 比较。`qe_convergence` 另可核对逐点输入输出与每原子阈值。容差应来自研究目标，比较末三档跨度和相关力、应力、带边。选定参数后优化，核对电子收敛、离子停止、最大力、应力及最终原子顺序。读取优化后的晶格和坐标，另建最终静态计算并复查关键参数。

`k`、`q`、`nkf`、`nqf` 和 `ngrid` 的快捷扫描生成 n×n×n 网格。低维或各向异性材料应手工指定三元组与真空收敛。`q` 对应 ph，`nkf`、`nqf`、`degaussw` 对应 EPW 细网格和展宽，`ngrid`、`scalebroad` 对应 ShengBTE。分别对比声子频率、迁移率、热导随参数的变化。保留计划内缺失点，直接导入这些量时采用 [convergence.csv](../examples/convergence.csv) 的列。

## 6. 交接电子、声子和输运数据

### QE 与 EPW

1. 保留静态 `out/前缀.save`。能带路径使用同一晶胞倒格基矢，断点显式记录。DOS 另做足够空带的致密网格 nscf。为每个下游阶段准备独立上游副本，前缀和 outdir 保持一致。检查 `bands-pp`、`dos`、`projwfc` 的产物和能量零点。DOS 文件须核对 eV 和态数归一化。
2. `ph` 读取该静态结果，保存完整动力学矩阵，EPW 还需相应 dvscf、模式及索引。`q2r` 核对 q 网格和文件齐全性，再由 [matdyn](https://www.quantum-espresso.org/Doc/INPUT_MATDYN.html) 生成频率与振型。保留有符号负频。近 Γ 软模先查截断、q 网格、ASR 与极性修正，再讨论不稳定性。
3. `epw-nscf` 需兼容的显式粗网格和足够空带。将粗网格电子、声子及微扰势按所用版本要求整理。`post check_qe_epw` 检查跨阶段输入，`post check_wannier_windows` 和 `post compare_wannier` 检查窗口与插值。通过后比较 SERTA 和迭代 BTE 的物理假设，分别扫描细网格、展宽和能量窗口。

~~~sh
python tools/flow.py plan epw-ibte
python tools/flow.py post check_qe_epw --help
python tools/flow.py post check_wannier_windows --help
python tools/flow.py post parse_epw_mobility --help
python tools/flow.py inspect epw-ibte ../runs/ibte/run.log
~~~

按温度、载流子类型及浓度逐块核对迭代证据。单个通道收敛、EPW 结束或打印迁移率都不能替代完整验证。不要直接把迁移率或线宽当成输运弛豫时间。

### VASP、Phonopy 与 ShengBTE

`vasp-relax` 结束后核对 CONTCAR 与 OUTCAR。用确认过的最终结构作静态计算。固定电荷的能带或 DOS 阶段需匹配 CHGCAR。`vasp-boltztrap` 提供致密网格能带，需用相应版本的外部输运程序生成后续数据。下面各命令均以已经核实的文件为输入，零点与能带区间仅为示意。将每组 `plot.csv` 放在独立目录下。

~~~sh
mkdir ../dos
mkdir ../bands
python tools/flow.py vasp-dos ../runs/dos/DOSCAR ../dos/plot.csv --reference fermi
python tools/flow.py vasp-bands ../runs/bands/EIGENVAL ../bands/plot.csv --cell ../assets/POSCAR --first 1 --last 6 --zero-ev 0
python tools/flow.py mass ../runs/mass/EIGENVAL ../analysis/mass.csv --cell ../assets/POSCAR --first 1 --center 3 --last 5 --band 2 --direction xx --material Si --model m1 --carrier n --verified-band
python tools/flow.py phonopy-band examples/mini/band.yaml ../analysis/plot.csv --frequency-unit THz --distance-unit relative
~~~

`mass` 面向单自旋列、同一带边直线段，手工确认带序未交换、极值和拟合区间。应变、弹性与形变势模型另用 `post calc_cij`、`post calc_mobility`，各自用 `--help` 核对单位。不能把示例参数或模型外推到任意体系。

有限位移为每个构型生成独立静态力计算，核对位移编号、原子排序、残余力和对称性后，用外部程序重建力常数。极性体系需同一原胞的介电与 Born 张量。`post make_control` 可辅助校对 CONTROL。用 `shengbte` 阶段生成候选，配套 FORCE_CONSTANTS_2ND 和 FORCE_CONSTANTS_3RD。保留迭代与 RTA 的区别，按 CONTROL 真实上限替换下方 50。

~~~sh
python tools/flow.py post make_control --help
python tools/flow.py inspect shengbte ../runs/bte/BTE.KappaTensorVsT_CONV --maxiter 50
python tools/flow.py post collect_kappa --help
python tools/flow.py post ngrid_gate --help
~~~

CONV 文件只证明写过表。核对每个温度是否触及上限、温区是否齐全、能量守恒、超胞和三阶截断、网格与展宽。不能把 RTA 或按平均自由程分段的表当作迭代结果。

已有逐模态 **RTA** 贡献表时，下面的例子将同频模式合并并按频率累积，保留零频。每行是已经计入 q 权重与体积的贡献，列依次为 THz、xx、yy、zz 和对角平均 W/(m·K)。`--verified-weights` 代表已人工核实。程序对每行平均值和同温独立 RTA 三个对角终值做相对容差检查。合成样例的四行有三个频率，末点为 1、1.2、1.4 W/(m·K)。注意旧提取器可能曾把第一 q 点所有模式置零，要回查光学支、简并权重和归一化。不要把该汇总用于替代 CONV。

~~~sh
mkdir ../rta
python tools/flow.py kappa-modes examples/mini/thermal_conductivity_freq.dat ../rta/plot.csv --rta examples/mini/BTE.KappaTensorVsT_RTA --temperature 500 --rel-tol 0.001 --verified-weights
python tools/research.py --standalone --data ../rta --open
~~~

## 7. 同条件下的热电分析和出图

沿用上面的 `../analysis` 目录。以下是第 2 节的合成数据，不能与自己的真实结果混合使用。建议另建 `../mini-results`。

~~~sh
mkdir ../mini-results
python tools/flow.py combine examples/trace.txt ../mini-results/transport.csv --tau examples/mini/tau.csv --conv examples/mini/BTE.KappaTensorVsT_CONV --maxiter 50 --volume-a3 55.30964718756183 --positive-means p --carrier n --material Synthetic --model TestOnly --verified-scalar
python tools/research.py --standalone --data ../mini-results --open
~~~

仅接受[约定的旧式十列 trace](analysis.md)。N 的正负要明确，体积须对应同一计算胞。τ 表头为 `T_K,carrier,tau_fs,evidence`，或直接使用配套形变势脚本的 `mu_tau_vs_T.csv`。逐温度精确匹配，无插值。`--verified-scalar` 表示已经核实标量近似、τ 适用性及晶格张量对角平均的合理性。对于各向异性材料请按张量关系另行计算后导入方向分量。

- 用 τ(fs)×10⁻¹⁵ 还原 σ/τ 和 κ₀/τ，S 用 V/K。PF = S²σ。只有输入为闭路 κ₀ 时才算 κₑ = κ₀ − PF·T，不能对开路值再扣一次。
- ZT = PF·T/(κₑ+κₗ)，热导统一 W/(m·K)。PF 显示 mW/(m·K²) 时先换回 W/(m·K²)。核实温度、浓度、结构、方向、散射模型与误差。不同模型各自最优值不可拼接。

### 导入自己的计算

~~~sh
python tools/flow.py record ../runs/si-cut/point-001 ../runs/si-cut/point-002 ../runs/si-cut/point-003 --archive ../archive --material Si --method QE --task cutoff1
python tools/research.py --root ../archive --data ../analysis --out ../study.html --open
~~~

`record` 只读显式指定的已准备目录。先比对输入与清单，再提取主输出和原始摘要。QE 与 EPW 读取 `run.log`，VASP 读取 `OUTCAR`，ShengBTE 读取 `BTE.KappaTensorVsT_CONV`。不同尝试按给定顺序分组。仅建新任务，不复制原始日志、波函数或势文件。请保留原件、作业号和版本清单。解析失败、缺少退出码或有冲突时回到原件，不能将归档当作验收。

1. 在“计算记录”和“参数对比”中核对卡片、实际输入与回显，点击证据返回相应文件。三列未覆盖的参数须查原始输入。[已有记录格式](records.md)仍可读。
2. `--data` 自动读取受支持的表格及同前缀 `*.dyn1.xml` 等。QE 能带、DOS/PDOS、matdyn 路径和位移提供同目录 [plots.json 示例](../tools/research_lab/README.md)。检查能量参考、路径断点、频率单位及原子序。`flvec` 已是位移，勿重复除以质量平方根。动画的时间尺度仅用于演示。
3. 打开收敛曲线或输运图，限定同一模型、通道及方向，查看点的证据和缺失原因。按[界面教程](guide.zh-CN.md)导出图表，保存同一批 CSV、图例、单位、参考能级和版本。`plot.csv` 可直接作为自定义曲线。离线页不会自行刷新，数据变化后生成新页。

## 8. 排查与复现

| 现象 | 下一步 |
| --- | --- |
| 目录存在、摘要缺失或校验不符 | 核对绑定清单、LF、大小写和原始版本，另建新目录。不要删除旧记录或改写旧摘要 |
| 找不到命令或 MPI 启动失败 | 核对计算节点模块、可执行路径、进程数、线程数和运行库。区分调度器日志与 run.log |
| 调度结束但输出不完整 | 分别检查调度状态、脚本退出码、引擎结束标志、数值收敛与科学适用性。`inspect` 返回 1 表示报告有疑点，2 表示命令或数据错误 |
| 图表空白或某点不参与计算 | 核对目录和标准文件名、温度、归一化、方向、密度单位、开路约定和证据。缺失不会补零 |

真实研究还应保存项目版本、解释器和包版本、求解器版本、输入来源与哈希、资源配置、执行回执、原始输出及独立复核结论。演练仅覆盖本地流程与合成数据。求解器的真实数值、目标集群、材料模型与可发表性须按各自环境验证。[维护与私有配置](maintenance.zh-CN.md)。
