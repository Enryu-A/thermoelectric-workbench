# 电子结构和绘图

## 固定结构与分支

用最终结构、已收敛设置做独立 `scf`。核对 `prefix`、`outdir`、电子数、体积、磁序和 `.save` 的电荷密度及 XML。记录输入、输出和程序版本。在隔离副本中启动各分支，保留同一哈密顿量。`nscf`、`bands` 可能沿用上游结构，核对实际回显，不能只改坐标卡期待结构更新。

| 目的 | pw.x | 下一步 |
|---|---|---|
| 高对称路径色散 | `calculation='bands'`，`K_POINTS crystal_b` 或已计算好的显式路径 | `bands.x`，核对 `filband.gnu`、实际分段和标记 |
| 电子态积分 | `calculation='nscf'`，密集均匀 k 网格 | `dos.x`、`projwfc.x` |
| 全局带边与能谷 | 均匀搜索后局部加密，显式核对候选极值 | 保留分数坐标、简并、能差和局部曲率 |
| Wannier 化 | `nscf`，按 EPW 要求给完整电子粗网格 | [电子与声子衔接](epw.md) |

路径须由当前原胞、倒格基与对称性确定。常规胞、原胞或超胞变换后不能复用旧分数坐标和累计距离。详记非连续路径断点，分段出图以免虚连。`nbnd` 要覆盖导带和分析窗口，不能按另一个体系的电子数猜测。若最低导带落在所算最高一条带，继续核查空带覆盖。

## 占据和零点

- 已验证有隙、固定占据的体系可用 `fixed`。对金属和窄带隙材料，结合不同网格、磁态、SOC 和展宽检查穿越费米面的能带。金属 SCF 可用 `smearing`，记录方法、`degauss` 和测试依据，不能强行固定占据以通过介电响应检查。
- 常规 `tetrahedra` 要求自动均匀网格及兼容对称性。不能将它套在高对称路径上。DOS 采用四面体还是展宽取决于目标版本、输入网格和后处理设置。以 7.0 为例，四面体分支要核对上游占据和后处理有无另给 `degauss`。网格和展宽都做敏感性检查。
- 区分费米能、最高占据能、最低未占据能、带隙中点和人为零点。没有费米能输出时不编造。比较不同图时记下共同参照及来源。固定占据输出的两能级差仅针对采样点，不能据此宣称基本带隙或直接带隙。
- 在全网格列出候选 VBM/CBM 及能量相近的不同谷，排除周期等价点，记录对称性、旋量、带序和是否重叠。验证局部极值与邻近方向。简并和多谷会影响有效质量及输运模型选择，交回 [热电流程](../../thermoelectric/references/pipeline.md)。

### 相同字段在不同程序中的单位

| 程序 | 采样间距与展宽 | 复核动作 |
|---|---|---|
| `pw.x` | 金属占据展宽 `degauss` 用 Ry | 与 k 网格一起测试。高对称线不能用于费米面积分 |
| `dos.x`、`projwfc.x` | `DeltaE` 用 eV，`degauss` 用 Ry | 分别核对两份输入、上游占据及实际积分方式。减小输出步长无法弥补偏稀的 k 网格 |
| `matdyn.x` 声子 DOS | `deltaE`、`degauss` 用 cm⁻¹ | 核对[声子积分](phonons.md)，不要沿用电子 DOS 数字 |
| `epw.x` | 输运的 `degaussw`、`fsthick` 用 eV | 前者控制展宽，后者控制参与的能量范围，均需独立测试 |

QE 7.0 常规四面体工作流先核对均匀网格和上游四面体设置，再核后处理有无显式给 `degauss`。若走展宽分支，未填值时还可能继承上游或按输出步长折算。对比 DOS 和 PDOS 前保留实际展宽来源。为防混淆，示例中若需 0.1 eV 高斯展宽，换成 Ry 约为 0.00735，不能把 0.1 直接填入 `degauss`。该数仅演示量纲。

## [能带绘图](../scripts/plot_qe_bands.py)

从项目根运行。以下示意保留文件能量标尺，不套用任何材料的费米能。输出目录须已存在，输出文件须为新文件。

```powershell
$q = '.dsh/skills/qe/scripts'
python -B -X utf8 "$q/plot_qe_bands.py" case/bands.dat.gnu --zero 0 --reference absolute --out case/bands.svg
```

- 每条带是连续两列数据，按空行分隔。第二列须是 eV。直接读实际横坐标。`--tick 1 Γ` 可重复添加从 1 起的标记，或用 `--labels case/sample_band.labelinfo.dat` 核查 Wannier90 的标号和距离。路径断开时拆分数据。
- `--reference VBM|Fermi|custom` 和 `--zero` 一起指定，画出 `E − zero`。`--ylim LOW HIGH` 给相对能量范围。仅在固定占据、单通道、带数明确时给 `--occupied N`，按每点本征值排序求路径价带顶与导带底、点序号和有符号差。发生能带重叠时负差需人工判读。
- 能带交叉附近核对 `bands.x` 的重排选项、对称性和投影，不能从排序后的能级直接推断轨道连续性。

## [DOS 与 PDOS 绘图](../scripts/plot_qe_dos.py)

`dos.x` 的 `&DOS` 与 `projwfc.x` 的 `&PROJWFC` 中给相同 `prefix` 和 `outdir`，对齐 `Emin/Emax/DeltaE`（eV）、积分方法和展宽。分别约定总表 `fildos` 和投影前缀 `filpdos`。投影数据按 `pdos_atm#N(X)_wfc#M(l)` 等文件的实际名称建立元素、原子序号、轨道、总角动量与通道映射。

```powershell
python -B -X utf8 "$q/plot_qe_dos.py" case/total.dos --pdos p "case/atom1.p" --pdos p "case/atom2.p" --zero 0 --reference absolute --out case/dos.pdf
```

- `atom1.p` 等是示意文件名，需替换为对应的单个原子波函数文件。重复标签按同一能量网格求和。选择 LDOS 已汇总的轨道列，避免再把各 m 分量重复加进去。总表最后的积分列不当作 DOS。能量单位 eV，DOS 单位 states/eV，先确认按当前胞或其他基准归一化。
- 共线双自旋加 `--spin`，上自旋为正，下自旋镜像。检查原始列名，不能把非共线投影的两分量直接当共线通道。自旋轨道耦合时按实际 j、mⱼ 和表头解释，特殊格式先核实，禁止机械改列。k 分辨格式另行处理。
- 在相同积分规则下核对总态数、电子数和投影漏失。原子投影基不一定完备，PDOS 积分不必等于全部价电子数。用逐带波函数投影和带边附近 PDOS 共同提出 Wannier 初猜，最后用插值验证。
