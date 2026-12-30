---
name: qe
description: Quantum ESPRESSO（QE）电子结构计算。用于 pw.x 输入和 UPF 检查、截断能与 k 点收敛、结构优化、SCF、能带、DOS/PDOS、电荷与磁性、日志排错，缺陷形成能与电荷态、DFPT 声子谱和虚频、Wannier90 能窗及 EPW 插值核对。热电输运和迁移率由 thermoelectric 统筹。
---

# Quantum ESPRESSO

先确定目标阶段、程序实际版本、材料电性、磁序与 SOC、结构来源和现有产物。优先检查已有文件。没有授权时只读，输入、日志及旧结果保持原样。项目默认核对 QE 7.0 和 EPW 5.4.1，版本来自项目记录，实际以本次输出横幅和可执行文件来源为准。

热电任务从 [thermoelectric](../thermoelectric/SKILL.md) 进入。仅在需要 QE 细节时使用下表。完成本阶段后把参数卡、文件摘要、检查结果和未决项交回热电流程。

| 当前问题 | 需要读的内容 |
|---|---|
| 从 POSCAR、CONTCAR 转入，跨引擎或输运接口 | [结构与引擎对照](references/cross-engine.md) |
| 写输入、提取参数卡、区分版本和单位 | [输入与参数卡](references/input.md) |
| 选 UPF、核对价电子、相对论类型和来源 | [赝势](references/pseudopotentials.md) |
| 决定截断能、k 点、展宽及收敛精度 | [收敛扫描](references/convergence.md) |
| 放松离子或晶胞，提取最终结构 | [结构优化](references/relaxation.md) |
| 固定结构计算、带边、DOS 与轨道投影、金属 | [电子结构与绘图](references/electronic.md) |
| 成键、电荷转移、ELF、自旋密度 | [实空间后处理](references/postprocessing.md) |
| 自旋极化、反铁磁、SOC、DFT+U | [磁性与关联](references/magnetism.md) |
| 空位、替位、带电缺陷、跃迁能级与掺杂 | [缺陷形成能和载流子](references/defects.md) |
| DFPT、虚频、LO–TO、声子 DOS、matdyn.x 与 EPW 频率对比 | [声子计算与逐点核对](references/phonons.md) |
| pw2wannier90.x、逐 k 选带、插值误差、电声耦合、迁移率前置检查 | [Wannier 与 EPW 衔接](references/epw.md) |
| 判断是否结束、收敛和可复用 | [分阶段验收与命令](references/validation.md) |
| 异常、未收敛、缺文件、重启 | [故障排查](references/errors.md) |
| 核实原教程、官方定义或版本差异 | [来源及勘误](references/resources.md) |

准备输入时先查[分阶段模板](../thermoelectric/templates/README.md)。`tools/jobkit.py` 的 pw.x 候选已调用下方输入检查器，实物和覆盖范围一致时复用回执。无 UPF 实物时须另核。普通 NSCF 与 EPW 全网格分别选取，接续时核对上游电荷和网格约定。

## 最短检查路径

以下命令从项目根运行。算例路径为示意，换成授权的本地副本。Python 3.10 及以上，数值对照用 NumPy，出图另用 Matplotlib。命令不启动电子结构计算。

```powershell
$q = '.dsh/skills/qe/scripts'
python -B -X utf8 "$q/check_qe_input.py" case/scf.in --upf-dir case/pseudo
python -B -X utf8 "$q/parse_qe.py" case/scf.out --stage scf
```

按条检查退出码、JSON 中的 `issues`、`warnings` 与覆盖范围。0 表示指定的机械检查通过，1 表示存在不符或证据不足，2 表示用法、读取、格式或输出路径错误。没有给出的材料无法验证。预检和日志提取不能代替运行授权、物理验收或独立复核。

## 执行边界

- 常规顺序为结构与赝势核对 → 截断能和网格测试 → 按需优化 → 最终 SCF → 分用途的能带、DOS 或 EPW。已有可信上游可按证据复用。带隙、投影窗口、U、载流子浓度、能量零点都必须有本次依据。
- 不将路径点、DOS 积分网格和 Wannier 全网格互换。SCF 采样单独收敛。不同分支从已验证的 SCF 副本派生，保留逻辑前缀，隔离各自临时目录，防止改写同一 `.save`。
- 提交前核对[独立预检清单](../hpc-preflight/SKILL.md)。工具不接入调度器。缺上游、文件仍在写或重启来源不清时停在诊断。

关于QE、DFPT 和 EPW，参见[计算教程](../../../docs/workflow.zh-CN.md)和[阶段参数、产物及检查](../../../docs/stages.zh-CN.md)。
