# 阶段与参数卡

[27 阶段命令和依赖](../../../../docs/stages.zh-CN.md)共用本目录定义。用 [flow.py](../../../../tools/flow.py) 的 example、structure、bind、prepare 和 sweep 命令完成结构、清单与调度脚本准备。下文的旧命令可继续使用。

在项目根运行 `python -B -X utf8 tools/jobkit.py list --brief` 查看完整清单。`show` 查看阶段定义，`card` 生成需要人工补齐的新卡。模板来自[阶段定义](stages.json)。字段只覆盖工具声明的输入子集。

| 路线 | 阶段 |
| --- | --- |
| pw.x | relax、vc-relax、scf、bands、nscf、epw-nscf |
| QE 后处理和声子 | ph、bands-pp、dos、projwfc、q2r、matdyn |
| EPW | epw-coarse、epw-serta、epw-ibte |
| VASP | vasp-relax、vasp-scf、vasp-bands、vasp-dos、vasp-boltztrap、vasp-mass、vasp-strain、vasp-elastic、vasp-born、vasp-ifc2、vasp-ifc3 |
| ShengBTE | shengbte |

`assets` 为相对路径到 SHA-256 的映射。`build` 只在新目录写候选输入、规范化参数卡与两份摘要清单。`check` 重新生成期望字节并核对现有文件。使用 `--assets` 时额外读取指定目录的实物。材料参数、上游充分性和程序兼容性仍要人工审查。不可把脚本退出 0 当作提交或计算授权。

[可运行示例](../../../../examples/README.md) · [运行前核对](../../hpc-preflight/SKILL.md)
