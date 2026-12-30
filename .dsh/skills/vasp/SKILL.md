---
name: vasp
description: 检查 VASP 结构、参数、网格、势文件映射、力与响应量，准备本地候选 INCAR。
---

# VASP 检查路径

先确认软件和势文件许可。按 [POSCAR 规范](https://www.vasp.at/wiki/index.php/POSCAR) 核实晶格缩放、坐标、元素顺序、数量及约束，逐项对应 [POTCAR](https://www.vasp.at/wiki/index.php/POTCAR) 的物种与价电子选择。仅在授权环境使用真实势文件。

- **输入**　运行 `python -B -X utf8 tools/jobkit.py show vasp-scf` 查看阶段。准备独立参数卡。生成的 INCAR 需要与本地 POSCAR、KPOINTS、势文件及上游输出一起核对。
- **结构和静态计算**　记录能量截断、k 点、展宽、磁性、SOC 和电子收敛。区分离子步和电子步，分别核对残余力、应力及停止原因。
- **能带与形变势**　确认带边附近采样方向、带序和共同能量参考。固定应变时核实晶格自由度和内部坐标的弛豫策略。
- **介电与声子**　检查 [LEPSILON](https://www.vasp.at/wiki/index.php/LEPSILON) 的适用性、电子响应、原子顺序和张量轴。有限位移使用一致超胞及数值参数。

[分析工具](../../../docs/analysis.md) · [声子检查](../phonopy/SKILL.md) · [运行前核对](../hpc-preflight/SKILL.md)

关于VASP 各静态、应变和有限位移阶段，参见[计算教程](../../../docs/workflow.zh-CN.md)和[阶段参数、产物及检查](../../../docs/stages.zh-CN.md)。
