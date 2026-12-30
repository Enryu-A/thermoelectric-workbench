# 热电研究台 · Thermoelectric Workbench

[English](README.md) · [在线演示](https://dkren821.github.io/thermoelectric-workbench/) · [图文教程](docs/guide.zh-CN.md) · [下载版本](https://github.com/dkren821/thermoelectric-workbench/releases) · [MIT 许可](LICENSE)

从一条 ZT 曲线回查温度、载流子浓度、方向和热导率，比较网格加密前后的变化，也可以直接转动晶胞查看原子振动。工作台把你指定的本地文件整理成一份离线 HTML 快照。

[![热电研究台的合成输运曲线，500 K 处 ZT 为 1](docs/images/transport.png)](https://dkren821.github.io/thermoelectric-workbench/#transport)

## 先用合成数据试一次

- [输运与 ZT](https://dkren821.github.io/thermoelectric-workbench/#transport) 选默认曲线的 500 K 点，核对功率因子 4 mW/(m·K²) 和 ZT = 1。
- [收敛分析](https://dkren821.github.io/thermoelectric-workbench/#scans) 保持绝对差判据，填入 2 并点击**评估**。比较末档变化 0.36 和末三档首尾差 1.26。
- [声子振动](https://dkren821.github.io/thermoelectric-workbench/#modes) 在 q = (½, 0, 0) 切换模式，拖动旋转晶胞，对比相邻晶胞的位移箭头。
- [科研图谱](https://dkren821.github.io/thermoelectric-workbench/#charts) 定位态密度曲线上的一个点，导出 CSV 复核原始序列。

演示里的材料、频率、参数和读数均为虚构。分析自己的数据请使用本地版。

## 在本机打开

[下载源码压缩包](https://github.com/dkren821/thermoelectric-workbench/archive/refs/heads/main.zip) 并解压。准备 Python 3.10 及以上和启用 JavaScript 的现代浏览器。工作台仅需 Python 标准库，在项目根目录运行即可。

```sh
python -B -X utf8 tools/research.py --standalone --data examples --open
```

Windows 也可以双击 `打开科研工作台.cmd` 打开空白页，在“输运分析”选择“载入演示”。本地版还提供作业监控、参数对比、资源与故障、计算记录及证据索引。作业状态来自转存记录，重新生成快照才能看到更新。**快照可能包含本地路径和研究数据，请勿直接公开。**

## 从哪个入口开始

| 目标 | 入口 |
| --- | --- |
| 导入 CSV、声子和作业记录 | [上手教程](docs/guide.zh-CN.md) · [字段和单位](tools/research_lab/README.md) · [目录示例](docs/records.md) |
| 准备 QE、EPW、VASP、ShengBTE 输入 | [27 个阶段的参数卡与摘要核对](examples/README.md) |
| 按阶段查热电工作流 | [8 个技能入口](docs/skills.md) · [热电总入口](.dsh/skills/thermoelectric/SKILL.md) · [QE 专项](.dsh/skills/qe/SKILL.md) |
| 检查后处理脚本的输入和限制 | [脚本索引](.dsh/skills/thermoelectric/scripts/README.md) · [科学适用范围](docs/methods.md) |

```sh
python -B -X utf8 tools/jobkit.py list --brief
python -B -X utf8 tools/jobkit.py show epw-ibte
python -B -X utf8 tools/guide.py pipeline 7.2
```

所有候选输入都需要人工核对。示例摘要是占位符，软件、赝势、力常数和上游结果由使用者按许可自行准备。工具不提交作业。数值后处理可能需要 [NumPy 和 Matplotlib](requirements.txt)。

[测试](tests/README.md) · [参与贡献](CONTRIBUTING.md) · [隐私和安全](SECURITY.md) · [第三方说明](THIRD_PARTY_NOTICES.md) · [引用信息](CITATION.cff)
