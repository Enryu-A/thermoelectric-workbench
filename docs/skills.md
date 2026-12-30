# Workflow guides · 技能入口

[Hands-on tutorial](workflow.md) · [计算教程](workflow.zh-CN.md) · [Stage reference](stages.md) · [只读作业查询](monitor.zh-CN.md)

Use the same tools from a terminal via python tools/flow.py plan or post. Keep site-specific policies in your private installation.

The repository includes eight Markdown guides with `name` and `description` metadata. Start at the thermoelectric guide and open only the sections relevant to the task. You can use these files directly without a specific assistant or plugin host. If your host reads `SKILL.md`, keep the relative directory structure and configure access to this repository explicitly. Commands assume the repository root.

| 任务 | 入口 |
| --- | --- |
| 热电总流程、ZT 与科学核对 | [thermoelectric](../.dsh/skills/thermoelectric/SKILL.md) |
| 结构、晶胞和坐标 | [structure-prep](../.dsh/skills/structure-prep/SKILL.md) |
| 参数与来源记录 | [comp-chem-workflow](../.dsh/skills/comp-chem-workflow/SKILL.md) |
| 运行前的本地检查清单 | [hpc-preflight](../.dsh/skills/hpc-preflight/SKILL.md) |
| Quantum ESPRESSO、DFPT、Wannier 与 EPW | [qe](../.dsh/skills/qe/SKILL.md) |
| VASP 输入和输出检查 | [vasp](../.dsh/skills/vasp/SKILL.md) |
| VASPKIT 后处理记录 | [vaspkit](../.dsh/skills/vaspkit/SKILL.md) |
| 有限位移与力常数 | [phonopy](../.dsh/skills/phonopy/SKILL.md) |

```sh
python -B -X utf8 tools/guide.py
python -B -X utf8 tools/guide.py pipeline 7.2
python -B -X utf8 tools/guide.py scripts parse_epw_mobility.py
python -B -X utf8 tools/guide.py errors --find FORCE_SETS
```

These guides provide reading paths, local checks and explanations. They contain no site login, scheduler integration or bundled electronic-structure engine. Confirm software versions and access rights independently. Use dedicated scratch folders for scripts that write results.

[Input cards](../examples/README.md) · [Offline viewer](guide.md) · [Numerical recipes](analysis.md)
