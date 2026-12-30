# Interpretation and limits · 科学适用范围

The examples test units, file conventions and program behavior. They are synthetic and carry no claim about a real material. The workbench does not verify a model against experiment.

## Transport

For an independently interpretable scalar or diagonal component, S is converted to V/K, σ to S/m, T to K and thermal conductivities to W/(m·K).

- PF = S²σ. The UI reports mW/(m·K²).
- When the supplied thermal term is the zero-field transport coefficient κ₀, use κₑ = κ₀ − S²σT for the zero-current electronic contribution. If the source already supplies the open-circuit term, use it once.
- ZT = PF × T / (κₑ + κL). Reject negative electronic terms or inconsistent thermal definitions. The local trace converter requires a positive lattice term.
- The scalar subtraction does not implement general tensor algebra. Check axes, off-diagonal coupling, signs, unit conversions, carrier channels and scattering assumptions before combining values.
- A maximum on the available grid is a sampled maximum. Test the grid boundaries and convergence before interpreting a peak.

## 计算和数据来源

| 检查 | 最低要求 |
| --- | --- |
| 结构和模型 | 记录原胞与超胞映射、轴、原子顺序、磁性、SOC、赝势和程序版本 |
| 数值收敛 | 逐项给出扫描点、控制变量、温度与通道覆盖、独立容差和停止理由 |
| 声子 | 区分直接计算与插值。核实 q、单位、质量权重、相位、声学支和虚频原因 |
| 迁移率 | 分开 SERTA、IBTE、形变势估计和实验口径。检查末轮完整性及通道收敛证据 |
| 弛豫时间 | 标明 transport、constant、DP 或反推口径。由迁移率反推的时间不能直接替代逐态寿命 |
| 晶格热导率 | 记录结构、二三阶力常数、截断、网格、温区、迭代收敛和单位。单凭文件名无法通过验收 |

[形变势模型的原始论文](https://doi.org/10.1039/C2NR30585B)中的三维近似依赖具体假设。拟合时检查带边简并、能量参考、线性区间和方向。报告误差或灵敏度。若模型和单位无法确认，保留诊断并停止推导。

[Workflow checks](../.dsh/skills/thermoelectric/references/validation.md) · [Conversion contracts](analysis.md) · [Example arithmetic](guide.md)
