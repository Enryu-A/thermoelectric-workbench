# 离子和晶胞优化

## 选择自由度

固定晶格只放松原子用 `calculation='relax'` 和 `&IONS`。要改变晶格才用 `'vc-relax'` 并加 `&CELL`。保留实验晶格、应变或基底约束时明确锁定方向，薄层不要让真空随三维外压任意变化。原子约束与晶格约束分别记录。`cell_dofree` 的实际含义以目标版本输入手册和晶格基为准。

| 位置 | 参数 | 复核 |
|---|---|---|
| CONTROL | `etot_conv_thr`、`forc_conv_thr`、`nstep` | 整胞能量变化（Ry）、原子力分量（Ry/bohr）及步数上限 |
| ELECTRONS | `conv_thr`、`electron_maxstep` | 内层 SCF 精度足以分辨外层力，逐步检查未收敛事件 |
| IONS | `ion_dynamics` | 常规 BFGS 优化用 `'bfgs'`，检查试步、回退和最终停止原因 |
| CELL | `cell_dynamics`、`press`、`press_conv_thr` | BFGS 变胞时核对外压与压力阈值（kbar）、完整应力和受限方向 |

## 读输出

从 [日志工具](../scripts/parse_qe.py) 选择 `--stage relax` 或 `--stage vc-relax`。当前自动路径要求 BFGS 收敛、最终坐标和原子力，变胞另查晶格与应力。其他优化器需人工判读。检查下列证据。

1. 看最后一次运行的每个电子步、未收敛和异常退出。仅看到 `End of BFGS Geometry Optimization`、`JOB DONE.` 或耗尽步数都不足。
2. 对照整胞能量变化与目标阈值、可动分量的最大绝对力和 SCF 力修正。`Total force` 是总体量，不能替代最大分量。工具给出包含受限方向的最大绝对分量，按约束单独判定。1 Ry/bohr 约 25.71 eV/Å。
3. 对照目标外压、残余应力张量和允许变化的方向。1 kbar = 0.1 GPa。若压力随截断变化明显，优先检查 Pulay 应力。检查变胞最后一次重建基组后的几何、力和应力。
4. 检查 `values.final_geometry`。从同一最终结构块成对提取晶格和坐标，保留单位、约束和原子顺序。检查体积、最近邻、对称性和磁序。不要将 `Begin/End final coordinates` 当成输入卡片。
5. 在独立目录准备最终固定结构 SCF。上游若没有力、日志截断或晶胞与坐标来源不同，停止下游放行，先核实已有证据。
