---
name: thermoelectric
description: 按结构、电子、声子、输运和热电优值组织本地检查，记录证据、单位、缺失项和适用范围。
---

# 热电工作流

从 [计算教程](../../../docs/workflow.zh-CN.md) 和 [27 阶段清单](../../../docs/stages.zh-CN.md) 选择需要的分支。在根目录运行 python tools/flow.py plan 阶段名，先查依赖、实物和人工判据。示例卡只演示格式。按结构与模型修改、bind 登记上游，再用 prepare 或单变量 sweep 准备全新目录。记录导入用 record，保留输出原件。离线回放使用 python tools/replay.py ../te-demo。

先问清需要核对的物性、物种、方向、温度、掺杂区间和已有文件。只读取当前阶段及必要上游。记录程序版本、参数来源、文件身份和物性单位。未获得运行授权时，限于解释、只读检查和本地候选。

| 已有材料或问题 | 继续阅读 |
| --- | --- |
| 结构或模型尚未固定 | [结构准备](../structure-prep/SKILL.md) · [流程顺序](references/pipeline.md) |
| QE、DFPT 或 EPW 输入 | [QE 专项](../qe/SKILL.md) · [迁移率](references/epw-mobility.md) |
| VASP、有限位移或力常数 | [VASP](../vasp/SKILL.md) · [Phonopy](../phonopy/SKILL.md) |
| 生成待核对输入 | [阶段和参数卡](templates/README.md) · [本地预检](../hpc-preflight/SKILL.md) |
| 后处理、拟合和 ZT | [脚本](scripts/README.md) · [输运](references/transport-electronic.md) · [工作台](../../../docs/guide.zh-CN.md) |
| 查询已有作业 | [只读作业查询](../../../docs/monitor.zh-CN.md) · [预检和授权](../hpc-preflight/SKILL.md) |
| 结果异常或准备引用 | [错误定位](references/errors.md) · [验收](references/validation.md) |

完成后给出已验证事实、未确认假设、证据位置和最小下一步。把程序结束、数值收敛和科学适用性分别说明。禁止用未确认收敛的历史块、口径未知的热导或不同条件下的最优点拼接 ZT。
