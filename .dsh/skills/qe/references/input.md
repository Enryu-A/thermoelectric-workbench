# 输入与参数卡

## 从最小检查开始

先核对运行工作目录和本次程序版本，再用 [输入检查器](../scripts/check_qe_input.py)。它读常用 namelist 和卡片子集，输出输入摘要、已识别的设置、种类、k 点和显式单位。它不执行 Fortran，也不读取输入中任意路径。给出 `--upf-dir` 才核验该目录内的 UPF 头。缺字典字段、未知卡片或未支持的命名段须查 [目标版本手册](resources.md)。

```powershell
$q = '.dsh/skills/qe/scripts'
python -B -X utf8 "$q/check_qe_input.py" case/scf.in --version 7.0 --upf-dir case/pseudo
```

`--version modern` 用于检查采用 HUBBARD 卡片的输入，不能证明目标二进制支持某种投影语法。默认旧式检查以 7.0 为准。两种模式均不替代目标版本解析器。

| 输入位置 | 先核对 | 易错处 |
|---|---|---|
| `&CONTROL` | `calculation`、`prefix`、`outdir`、`pseudo_dir`、`tstress`、`tprnfor` | `calculation` 属于本段。相对路径按启动工作目录解析。重启与新计算读电荷不同 |
| `&SYSTEM` | `ibrav`、`nat`、`ntyp`、截断、带数、占据、自旋 | `nat` 是当前晶胞的原子数，`ntyp` 是物种标签数。同元素的两个磁性子晶格可用不同标签 |
| `&ELECTRONS` | `conv_thr`、混合与对角化 | `conv_thr` 是整个体系估计能量误差阈值，单位 Ry，随体系尺度复核 |
| `&IONS`、`&CELL` | [离子与晶胞自由度](relaxation.md) | 固定结构不用变胞段，弛豫阈值 `etot_conv_thr`、`forc_conv_thr` 在 CONTROL |
| `ATOMIC_SPECIES` | 每行标签、质量、UPF 文件 | 按标签映射，质量和同位素需记录。核对 [价电子](pseudopotentials.md) |
| `CELL_PARAMETERS`、`ATOMIC_POSITIONS` | 晶格行向量、坐标、可动方向 | `ibrav=0` 显式给三矢量。`angstrom`、`bohr`、`alat` 与分数坐标 `crystal` 分清；原子约束 0 固定、1 可动 |
| `K_POINTS` | 网格、偏移或显式坐标及权重 | `automatic` 后三个偏移各取 0/1；`gamma` 后没有点表；`crystal_b` 的第四列控制插点，不能当积分权重 |

字符串带引号，逻辑值优先 `.true.` 或 `.false.`，每段单独以 `/` 收尾。支持引号内路径和感叹号、行尾注释、同一行多赋值及 D 指数。不支持跨行字符串、任意 Fortran 表达式、所有晶体空间群卡片或完整版本语法。多行数组、未知参数、特殊约束要对照原文件。

## 单位和交接记录

- `celldm(1)` 用 bohr，`A` 用 Å。避免同时给两套标度。用 `ibrav=0` 和绝对单位时直接写真实矢量。核对回显的体积、角和最近邻距离。
- `ecutwfc`、`ecutrho`、`degauss`、总能量用 Ry。1 Ry 约为 13.605693 eV，1 bohr 约为 0.529177 Å。能带文件、常见 DOS 能量列和 Hubbard U 用 eV。不能对整个文件统一乘换算因子。
- `prefix` 标识同一计算的数据，`outdir` 存放临时数据。后续程序必须读到正确的 `prefix.save`。同名不保证文件同源，检查上游摘要、结构、时间、目录和实际版本。

将 JSON 的 `source` 和 `card` 与以下现场记录放在同一份参数卡中，未测项填“未核实”。

| 类别 | 需补的现场证据 |
|---|---|
| 身份 | 算例、阶段、上游摘要、作业号、工作目录、程序横幅、构建与 MPI、运行时间 |
| 结构 | 来源、晶胞类型和变换矩阵、元素顺序、原子坐标及约束、体积和单位 |
| 哈密顿量 | UPF 来源、SHA-256、价电子和半芯态、XC、相对论类型、磁序、自旋、U 和投影定义 |
| 数值设置 | 两个截断、k 点和偏移、占据与展宽、空带、电子与离子阈值、测试范围和通过理由 |
| 结果 | 日志摘要、收尾与失败行、最终力应力、带边和坐标系、能量零点、投影及插值检查 |
| 下游 | 计划使用的分支、产物清单、缺项、历史影响和复核结论 |
