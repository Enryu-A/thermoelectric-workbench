# QE 到 EPW 的文件交接和失败诊断

[English](epw.md) · [先完成硅算例](real.zh-CN.md#si) · [阶段手册](stages.zh-CN.md) · [作业监控](monitor.zh-CN.md)

`epw-assets` 将已完成的 SCF、PH 和 EPW 专用 NSCF 整理到**新的私人目录**。它只读原件，不移动波函数，不启动 EPW。这个命令适用于本项目的 `teflow/run-1` 目录。Windows 本机实测中，专用 NSCF 和文件整理成功，EPW 6.0 随后中途退出。没有得到可用的电声矩阵、迁移率或热电结果。

## 1. 区分两种 NSCF

下列命令承接[硅算例](real.zh-CN.md#si)的 `../onecore.json`、55 Ry SCF 和 `phonons`。本步骤与 DOS 所用 6×6×6 对称约化采样分开。第一行只生成输入。第二行使用本机算力，已有对应结果时直接跳至下一节。

~~~sh
python examples/real/si_epw.py --config ../onecore.json
bash ../si-runs/epw-nscf/run.sh
python tools/flow.py inspect epw-nscf ../si-runs/epw-nscf/run.log
~~~

核对 `epw-nscf.in` 和 `run.log`。示例给出 4×4×4 的 64 个 [0,1) 显式等权 k 点，`nosym` 与 `noinv` 为真，12 条带。沿每个倒格矢的 k 网格数能被 q 网格数整除。用真实本征值逐 k 核对 `epw-request.json`。本机示例中两个 Si 各用四个 sp³ 投影，子空间维数 8。原始 eV 标尺下，最大第 8 带能量约 16.3472，最小第 9 带约 12.6873。外窗上限 17 eV、冻结区间 −6 到 8 eV 满足本次抽样的态数约束。这个选择仍然需要插值比对，不能移植为通用参数。

## 2. 整理前置文件

~~~sh
python tools/flow.py epw-assets ../si-runs/cutoff/point-003 ../si-runs/phonons ../si-runs/epw-nscf ../si-runs/epw-request.json ../epw-handoff
~~~

参数按顺序为 SCF、PH、EPW 专用 NSCF、人工核实的粗网格请求卡和新目录。对其他材料，用 `python tools/flow.py card epw-coarse ../request.json` 建卡。填写真实的 `prefix`、`nbndsub`、投影、能窗、粗网格与算法选择。`assets` 留空对象 `{}`，`dvscf_dir` 用 `./save/`。每次处理保留原始卡和求解器输出。

- 支持范围为 QE 7.x 常规三维无偏移网格、标量非磁体系、UPF v2 NC 或 US、XML 动力学矩阵、单个 `out/_ph0`、每 q 一个势微扰及每 k 一个 `wfcN.dat`。命名与 [QE 7.5 的 pp.py](https://github.com/QEF/q-e/blob/qe-7.5/EPW/bin/pp.py) 对应。PAW、磁性、SOC、HDF5、并行分片、其他目录布局及长程修正需要另行处理。
- 核对输入与退出码、前缀、胞和物种、电荷及 schema 摘要、UPF、k+q 闭合和 PH 索引。比较索引、`control_ph.xml` 与动力学矩阵的 q 坐标，核对 `patterns.N.xml` 编号。PH 卡声明的波函数必须与 SCF 原件、PH 输入副本的清单和摘要相符。矩阵文件须含 `GEOMETRY_INFO/AT`。程序用实空间基矢把 q 转回倒格分数坐标，对网格取模后排除重复点和离网点。它不会重新生成晶体点群或证明所有不可约点已覆盖。文件放入 `assets/out/PREFIX.save`、`assets/save/PREFIX.phsave`、`assets/save/PREFIX.dyn_qN.xml` 和 `assets/save/PREFIX.dvscf_qN`。原网格索引另存为 `assets/PREFIX.dyn0.xml`。同名旧目录一律保留。
- 退出 0 时检查 `review.json` 的告警并复核 `bound.json`。退出 1 时保留原始日志冲突、`needs-review.json` 和材料副本，只作诊断。退出 2 表示操作或输入错误，请查看终端消息。若中断，保留不完整目录，另选新位置。没有自动执行、覆盖或调度操作。

本机转存了 92 个文件。SCF 读入的 UPF 为 LF，Windows 写入 `.save` 的副本为 CRLF。两份原始 SHA-256 不同，消除 CRLF 后逐字节相同。核实 SCF 与 NSCF 日志各自对应的原文件后，仍保留原有 MD5 差异提示和退出码 1。检查 `potential_checks`、原件及上游记录。不要靠改摘要、重命名待复核卡或删除告警放行。

## 3. 分清计算结束与物理有效性

仅在源文件一致、前置检查通过且所用求解器兼容后才准备运行目录。以下两行分别对应准备和计算结束后的只读检查，中间由研究者按所在站点要求执行。

~~~sh
python tools/flow.py prepare ../epw-handoff/bound.json --assets ../epw-handoff/assets --config ../onecore.json --name epw-coarse
python tools/flow.py inspect epw-coarse ../si-runs/epw-coarse/run.log
~~~

准备前在配置的 `executables` 中核对 `epw.x`。本次使用 [Windows QE 7.5 构建](https://github.com/QMatSuite/quantum-espresso-windows-exe/releases/tag/qe-7.5-win-oneapi-msmpi)，Wannier90 报告完成，随后 EPW 在晶体对称性输出后终止。Bash 记录退出 127，另一次隔离原生诊断返回 `0xC0000374`。监控显示失败，解析器缺少收尾标记。上游[问题 847](https://gitlab.com/QEF/q-e/-/work_items/847)涉及相似步骤，所报告的构建与本次不同，未证实同一根因。勿关闭所需的对称性设置，勿复用这批不完整的矩阵。换兼容构建时按版本核对所有上游二进制文件。

得到成功的粗网格结果后，使用 `post check_wannier_windows`、`post compare_wannier` 与 `post compare_qe_phonons` 核对能窗、能带及声子插值。再按[EPW 输入说明](https://docs.epw-code.org/Inputs/Inputs.html)和[通用教程](workflow.zh-CN.md)分别处理浓度符号、极性项、温度、展宽、细网格与 SERTA / IBTE 收敛。禁止把程序退出或部分 `ukk` 文件当成迁移率结果。
