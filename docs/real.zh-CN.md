# 用本机求解器复现两个小算例

[English](real.md) · [通用流程](workflow.zh-CN.md) · [27 阶段](stages.zh-CN.md) · [作业查询](monitor.zh-CN.md)

这些命令在项目根目录执行。选择新的仓库外目录，先保存软件版本和配置。仓库不含本机算出的原始结果、求解器或赝势。下面的参考数值来自一次单核运行，仅用于检查流程、单位和文件交接。

| 目标 | 运行内容 | 能检验什么 |
| --- | --- | --- |
| [合成回放](../examples/mini/README.md) | 不调用求解器 | SCF 表格、输运单位、PF 和 ZT 的已知答案 |
| [铝声子](#al) | ASE 的 EMT 势、Phonopy 有限位移 | 力、力常数、声子谱、网格与单位回读 |
| [硅电子和声子](#si) | QE 的 11 次本机运行 | 从结构、截断能到能带、DOS、DFPT、振型和结果归档 |

<a id="al"></a>
## 铝的有限位移声子谱

在独立环境装[可选依赖](../examples/real/requirements-al.txt)。下面给出本次实测的 Python 3.13 环境。Windows 可用 `py -3.13 -m venv ../te-al-env`，激活命令为 `../te-al-env/Scripts/Activate.ps1`。如果激活受限，直接使用该环境的 `python.exe` 代替下面的 `python`。

~~~sh
python3.13 -m venv ../te-al-env
. ../te-al-env/bin/activate
python -m pip install -r examples/real/requirements-al.txt
python examples/real/al_phonons.py ../al-report
~~~

[脚本](../examples/real/al_phonons.py)在 3.8–4.3 Å 内最小化 fcc Al 的每原子能量。用 [ASE EMT](https://docs.ase-lib.org/ase/calculators/emt.html) 计算正负位移的力，交给 [Phonopy](https://phonopy.github.io/phonopy/phonopy-module.html) 求力常数。在 Γ–X–Γ–L 各段采 31 点，保留共用端点。距离单位是 Å⁻¹，采用不带 2π 的约定。主算例使用 4×4×4 超胞和 0.01 Å 位移。脚本分别改变超胞和位移，检查合力漂移、Γ 平移模及 279 个频率的往返误差。

打开 `../al-report/phonons.html` 的「科研图谱」，选 Phonopy。`Al.vasp`、`phonopy.yaml`、`band.yaml` 和 `analysis/plot.csv` 支持追溯，`evidence.json` 记录版本和文件摘要。独立导入可用下列命令。

~~~sh
python tools/flow.py phonopy-band ../al-report/band.yaml ../al-table.csv --frequency-unit THz --distance-unit 1/angstrom
~~~

本次得到晶格常数约 3.99427 Å，X 点三支约 5.63376、5.63376、8.60034 THz。将超胞增至 5×5×5 或把位移减半时，各自最大变化约 0.00306 和 0.000314 THz。EMT 是经验势，抽样路径和这两次灵敏度检查无法证明整个布里渊区稳定，也没有计算热导率。

<a id="si"></a>
## 硅的电子、声子和离线工作台

### 1. 配置与实物

使用 Python 3.10+，安装 `python -m pip install -r requirements.txt`。还需要 Bash、`sha256sum` 和含 PW、PH、PP 的 QE。Linux 可将程序放进 PATH。Windows 本次使用 Git Bash、[QMatSuite 的 QE 7.5 构建](https://github.com/QMatSuite/quantum-espresso-windows-exe/releases/tag/qe-7.5-win-oneapi-msmpi)及其配套运行库。请按发行方要求配置，先确认 `bash --version` 选中预期的 Bash。不要混用 WSL 的路径和原生可执行路径。测试所用压缩包 SHA-256 为 `e50ec7368a5b7a964eb5084e0a13464ba2628d4e147c16227e876002ea34fdf7`。

1. 复制 [onecore.example.json](../examples/real/onecore.example.json) 到仓库外的 `../onecore.json`。Linux 用 `cp examples/real/onecore.example.json ../onecore.json`，PowerShell 用 `Copy-Item examples/real/onecore.example.json ../onecore.json`。核对七个程序名，Windows 将每一项的值改成如 `D:/qe/bin/pw.exe` 的本机路径。`run_root` 相对配置文件解析，默认结果在 `../si-runs`。保留 local、单进程单线程和空 launcher。
2. 从 [QE 赝势库](https://pseudopotentials.quantum-espresso.org/legacy_tables/ps-library/si) 获取 [Si.pbe-n-rrkjus_psl.1.0.0.UPF](https://pseudopotentials.quantum-espresso.org/upf_files/Si.pbe-n-rrkjus_psl.1.0.0.UPF)，按使用条件保存为 `../si-assets/pseudo/Si.upf`。使用原始字节，SHA-256 应为 `669fb75395a9d26973b0ea1ce8223bbcb30d3396c5d48bf5e794d1243c52375a`。若不同，检查下载内容和换行。改势需新建普通研究卡并重做收敛验证。
3. [脚本](../examples/real/si_qe.py)从[双原子原胞](../examples/si/Si.vasp)读取晶格和原子序。固定常规晶格常数 5.43 Å。本例直接研究给定结构，未做结构优化。沿用 PBE、标量相对论赝势、固定占据 SCF、4×4×4 Γ 中心 k 网格、`ecutrho=400` Ry、`conv_thr=1e-9`。对其他材料先按[通用教程](workflow.zh-CN.md)确定占据、磁性、SOC、弛豫和精度。

### 2. 二选一运行

**逐阶段准备**便于审核和接续。下列 Python 命令只写入新目录。仅 Bash 命令启动实际本机计算。每次确认退出码为零，检查 `run.log` 和所需输出后再继续。失败时停下保留现场，避免在原目录重投。

~~~sh
python examples/real/si_qe.py cutoff --config ../onecore.json --assets ../si-assets
bash ../si-runs/cutoff/point-001/run.sh
bash ../si-runs/cutoff/point-002/run.sh
bash ../si-runs/cutoff/point-003/run.sh
python tools/flow.py inspect scf ../si-runs/cutoff/point-003/run.log
python examples/real/si_qe.py nscf --config ../onecore.json
bash ../si-runs/nscf/run.sh
python examples/real/si_qe.py dos --config ../onecore.json
bash ../si-runs/dos/run.sh
python examples/real/si_qe.py projwfc --config ../onecore.json
bash ../si-runs/projwfc/run.sh
python examples/real/si_qe.py bands --config ../onecore.json
bash ../si-runs/bands/run.sh
python examples/real/si_qe.py bands-pp --config ../onecore.json
bash ../si-runs/bands-pp/run.sh
python examples/real/si_qe.py phonons --config ../onecore.json
bash ../si-runs/phonons/run.sh
python examples/real/si_qe.py q2r --config ../onecore.json
bash ../si-runs/q2r/run.sh
python examples/real/si_qe.py matdyn --config ../onecore.json
bash ../si-runs/matdyn/run.sh
python examples/real/si_qe.py report --config ../onecore.json --dest ../si-report
~~~

**一次执行**适用于已经核实配置且尚无 `run_root` 的情况。以下命令真的消耗本机算力，串行运行 11 次并生成报告。只支持本地配置，无调度器提交。单步失败会停下，已完成的部分保留。中断后先核对作业与 `run.status`，从上面尚未准备的下一步继续。仅重建报告用 `report` 和新 `--dest`。

~~~sh
python examples/real/si_qe.py all --config ../onecore.json --assets ../si-assets --dest ../si-report --execute-local
~~~

### 3. 每条分支如何核对

| 输入与依赖 | 产物与检查 |
| --- | --- |
| `cutoff` 三档 45、50、55 Ry | 每个原胞的总能依次约 −22.82594551、−22.82598524、−22.82599922 Ry。50 到 55 Ry 的差约 0.0951 meV/原子，按两原子换算。55 Ry 是本例的固定选择，仍要独立验证 k、q、截断能和目标物性。 |
| 55 Ry 的 `out/si.save` → `nscf` → `dos`、`projwfc` | 6×6×6、12 条带、四面体占据。两者 `DeltaE=0.05` eV。本机总 DOS 539 点，投影程序 540 点。分两张图，投影与 `si.pdos_tot` 的第 2 列总 DOS 对照。第 3 列是投影和。各原子的 LDOS 按 s、p 合并，保留原网格。参阅 [projwfc 规定](https://www.quantum-espresso.org/Doc/INPUT_PROJWFC.html)。 |
| 55 Ry 的 `out/si.save` → `bands` → `bands-pp` | 12 条带，Γ–X–Γ–L 共 61 点，`si.bands.gnu`。能量用 QE 原始 eV 零点。该抽样无法确立全局带隙。 |
| 同一 SCF → `phonons` → `q2r` → `matdyn` | 2×2×2 q 网格，`tr2_ph=1e-12`，非极性硅，ASR 为 crystal。[q2r](https://www.quantum-espresso.org/Doc/INPUT_Q2R.html) 接收 `si.dyn0` 和三个编号 XML。该版本产生 `si.fc.xml.xml`，脚本只接受唯一匹配的实际产物。 |
| `si.freq` 与 `si.modes` | [QE 7.5 的 matdyn](https://github.com/QEF/q-e/blob/qe-7.5/PHonon/PH/matdyn.f90#L749-L774) 写入三个 q 分量和 `wq`，频率为有符号 cm⁻¹。按前三列算路径，乘 0.0299792458 换算到 THz，逐项对照 61×6 个振型频率。本次最大差 1.82×10⁻⁶ THz。Γ 光学模约 523.19 cm⁻¹。 |

### 4. 看结果和排查

单独的后续练习见[全网格 NSCF 和 EPW 诊断](epw.zh-CN.md)。

打开 `../si-report/workbench.html`，进入「作业查询」筛选 `q2r`，在「收敛分析」设自己的容差，在「科研图谱」选两份 DOS 或能带，在「声子振动」切换三个 DFPT 原始点与 61 个插值点。图表可以导出 SVG、PNG 及 CSV。`archive` 保存输入和解析记录，`analysis` 保存绘图文件，`evidence.json` 可按摘要追溯。保留原始 `si-runs` 用于复查。工作台会记录本机路径和日志片段，请私下保存。

- 提示输入或上游变化时，复查原始 `params.json`、`run.sha256`、`out/si.save` 和对应日志。切勿改摘要来跳过报错。
- 缺少 `JOB DONE.`、退出非零、索引不全或频率不匹配时先查原始产物。需要换求解器、网格或输出格式时，用通用卡片另建目录，避免套用固定参考值。
- 这里没有运行 EPW、VASP、ShengBTE 或远程队列，也没有从上述两种材料推算 ZT。正式科研使用仍需验证模型、收敛性、输运口径与温度匹配。
