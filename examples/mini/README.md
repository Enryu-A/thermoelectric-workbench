# Synthetic replay · 合成回放

Run from the repository root with NumPy available. Choose a fresh output directory.

~~~sh
python tools/replay.py ../te-demo --open
~~~

The [runner](../../tools/replay.py) reads a two-site Direct cell, generates 35, 40 and 45 Ry SCF trial inputs, inserts **fabricated** energy readings (−10, −10.005 and −10.0052 Ry), and collects them through the QE parser. It combines the separate synthetic [trace](../trace.txt) with a scalar time and diagonal CONV fixture. It also embeds an artificial [mode](../demo.dyn1.xml) and simulated queue states. These fixtures test independent interfaces. No calculation derived the transport or phonon data from the electronic inputs. The one-atom band.yaml tests the Phonopy adapter separately.

At 500 K the middle electron row has N = −0.001 per cell and volume 55.3096471876 Å³, so |N| × 10²⁴ / V ≈ 1.8080 × 10¹⁹ cm⁻³. With τ = 10 fs, σ/τ = 10¹⁹ and κ₀/τ = 2.8 × 10¹⁴ in SI, expect σ = 100000 S/m and κ₀ = 2.8 W/(m K). S = −200 µV/K gives PF = 0.004 W/(m K²). The open-circuit subtraction gives 0.8 W/(m K). Adding κL = 1.2 yields ZT = 1. The older built-in demo uses a different density.

回放使用双原子结构，依次生成三档 SCF 候选、写入合成日志、提取能量、合成输运表并生成离线工作台。电子、声子和输运数据是独立构造的测试夹具，彼此不构成真实物理推导。另一个单原子 band.yaml 仅测试 Phonopy 转换。程序不调用求解器、不连接服务器。每次换新目录，按数值和原始输入摘要比较，网页时间及本地路径会变化。

| Output | 核对内容 |
| --- | --- |
| cutoff/scan.json, point-*/params.json | 三个档位及各自卡片摘要 |
| analysis/convergence.csv | 末档绝对差 0.0002 Ry，三档首尾差 0.0052 Ry |
| analysis/transport.csv | 500 K 中间浓度约 1.8080 × 10¹⁹ cm⁻³，开路电子热导 0.8 W/(m·K)，PF 为 4 mW/(m·K²)，ZT 为 1 |
| synthetic.jobs.json | 四个合成作业，103 有 SCF 标记，106 为失败示例 |
| workbench.html, evidence.json | 离线分析与文件摘要。未授权计算和科学放行 |

[Calculation tutorial](../../docs/workflow.md) · [中文教程](../../docs/workflow.zh-CN.md)

The reciprocal segments in path.json test formatting only. The thermal_conductivity_freq.dat rows sum to xx=1, yy=1.2 and zz=1.4 W/(m K) in the separate synthetic RTA fixture. These are preweighted contributions. Use the [tutorial](../../docs/workflow.md) for kappa-modes. 路径与 RTA 表均为合成示例，不用于真实材料结论。
