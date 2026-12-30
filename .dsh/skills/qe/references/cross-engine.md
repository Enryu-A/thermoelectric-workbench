# 结构转换和跨软件衔接

## 从 VASP 结构进入 QE

1. 读取有来源且通过验收的最终结构。根据 [POSCAR 规范](https://www.vasp.at/wiki/index.php/POSCAR) 还原缩放后的三行晶格。单个正缩放因子同时作用于晶格及 Cartesian 坐标，负标量表示目标体积。三轴系数、约束、速度段和无元素行的旧格式必须按实际语义处理，不能直接按行复制。缺少物种顺序证据时停下核实。
2. 推荐用实长晶格 `CELL_PARAMETERS angstrom`、`ibrav=0` 和分数坐标 `ATOMIC_POSITIONS crystal`。以行向量为例，`r = f A`，`f = r A⁻¹`。核对有向体积、化学计量、最近邻和坐标回转误差。原点平移和周期映射须有记录。
3. 若从常规胞换到原胞，记录晶格变换、原点、原子置换及重复原子的消解依据。行基 `A′ = M A` 时同原点的 `f′ = f M⁻¹`，倒格行基 `B′ = M⁻ᵀ B`，同一个物理 k 矢量的分数坐标为 `k′ = k Mᵀ`。核对倒格基是否含 2π、路径折叠、谷简并和约束方向。
4. VASP 选择性动力学的方向按直接晶格基解释。对于斜晶格，逐原子判断新约束是否仍表达原来的位移子空间。核对力方向，必要时重建约束，不能只把 T/F 机械改成 1/0。
5. 独立选择 QE 赝势并做 [收敛检查](convergence.md)。只记录 VASP 侧允许使用的标识与参数，不导出、转换或复制 POTCAR 内容。分别保留两边版本和参考势，绝对总能和带边零点不能跨赝势直接相减。

## 参数只作功能对照

| VASP | QE | 关键差异 |
|---|---|---|
| POSCAR、CONTCAR | 晶格与原子卡片 | 比对相同结构和原子顺序 |
| POTCAR | UPF | 逐元素核对 XC、价层、半芯和相对论处理 |
| ENCUT | ecutwfc | eV 与 Ry，基组需重新收敛 |
| ENAUG、FFT 设置 | ecutrho、FFT 网格 | 对象并非一一对应，检查增强电荷和实际网格 |
| EDIFF | conv_thr | 迭代停止量不同，不能只做单位换算 |
| 负 EDIFFG | forc_conv_thr | VASP 检查力范数，QE BFGS 检查分量；eV/Å 与 Ry/bohr |
| KPOINTS | K_POINTS | 路径、移位、对称约化、权重与完整网格分别核对 |
| ISMEAR、SIGMA | occupations、smearing、degauss | 方法和能量展宽定义需要匹配 |
| NBANDS | nbnd | 带数和自旋简并随方法改变 |
| ISPIN、MAGMOM、LSORBIT | nspin、starting_magnetization、noncolin、lspinorb | 原子初猜与按物种给定的量不同，见 [磁性](magnetism.md) |
| ISIF、IBRION | calculation、ion_dynamics、cell_dynamics、cell_dofree | 分别比较优化器、自由度、应力和外压 |

## QE → BoltzTraP2

项目记录的 BoltzTraP2 24.1.1 源码中，`dft.py` 注册了 `ESPRESSOLoader`，会查找符合 QE schema 的 XML。单独准备包含唯一目标 XML 的只读输入目录，避免多个 XML 或其他引擎输入同时被识别。配对检查文件摘要、程序横幅、最终晶胞、能量单位、电子数、晶体 k 点、对称性、自旋权重、费米能及带数。确认读取器实际选中 Quantum ESPRESSO，特别检查固定占据时缺少费米能、自旋拆分和 SOC 的解析结果。

选择供积分的稠密均匀网格，带数覆盖目标温度、化学势和掺杂区间。高对称路径及绘图用的 `.gnu` 不能替代三维积分数据。插值后与独立 DFT 点对照，再检查速度、张量方向、浓度符号、体积、单位和网格收敛。转换前后先核实同一物理量；不把不同 τ 模型的 σ/τ、σ、κₑ 或功率因子互换。

接入 [电子输运对照路线](../../thermoelectric/references/transport-electronic.md)，保留主链原有口径。这里只核实读取器接口，不自动转换或运行输运。若本地安装版本、XML 格式或读入张量未验证，停在诊断。
