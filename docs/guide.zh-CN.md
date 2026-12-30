# 用一个合成算例走通热电研究台

[English](guide.md) · [返回首页](../README.zh-CN.md) · [打开演示](https://dkren821.github.io/thermoelectric-workbench/)

本地版的「计算流程」可下载阶段卡片，详见[计算教程](workflow.zh-CN.md)。独立的「作业查询」可读快照或通过[本机服务](monitor.zh-CN.md)只读刷新队列。

先在网页验证一个读数，再用本地 CSV 复现。演示材料、频率和参数均为虚构，不能用作科研数据。

## 1. 手算一个 ZT 点

打开[输运与 ZT](https://dkren821.github.io/thermoelectric-workbench/#transport)，保持默认的 xx 方向、电子通道和 10¹⁹ cm⁻³ 浓度，查看 500 K 的采样点。对照 [transport.csv](../examples/transport.csv) 的第二行数据。

1. 把塞贝克系数 −200 µV/K 换成 −0.0002 V/K，平方后乘以电导率 100000 S/m，得到功率因子 0.004 W/(m·K²)，即 4 mW/(m·K²)。
2. 开路电子热导率 0.8 与晶格热导率 1.2 相加，得到总热导率 2 W/(m·K)。
3. 功率因子乘以 500 K 再除以总热导率，得到 **ZT = 1**。换成其他方向或浓度时，需要重新选取同一工况下的全部输入。

内置演示故意保留少量不符合条件的行。遇到缺点先看原因，例如开路电子热导率为负时，该点不能参与 ZT 比较。

## 2. 看看为什么要对比末三档

打开[收敛分析](https://dkren821.github.io/thermoelectric-workbench/#scans)，保持第一组工况和“绝对差”，输入容差 **2**，点击“评估”。末三档迁移率依次为 178.74、179.64 和 180 cm²/(V·s)。末档只变了 0.36，而首尾相差 1.26。将容差改成 **1** 再评估，末档变化仍小于容差，首尾差已超过容差。

[![合成迁移率随网格变化，容差为 2](images/convergence.png)](https://dkren821.github.io/thermoelectric-workbench/#scans)

这只说明当前物性与工况符合所填判据。判断是否停止加密，还要复核全部目标温度、方向、载流子通道和其他联动参数。

## 3. 从 q 点看位移

打开[声子振动](https://dkren821.github.io/thermoelectric-workbench/#modes)，选择 q = (½, 0, 0)，切换不同模式，拖动旋转并观察 x 方向相邻晶胞的位移箭头。点击“播放”观察变化。“振幅”和“速度”只影响展示。

[![合成双原子晶胞与位移箭头](images/phonons.png)](https://dkren821.github.io/thermoelectric-workbench/#modes)

在[科研图谱](https://dkren821.github.io/thermoelectric-workbench/#charts)悬停读数，点击固定采样点。“来源”给出数据出处，SVG、PNG 和 CSV 分别用于矢量图、位图和数据导出。

## 4. 换成本地数据

在项目根目录执行。第一条读取合成文件，第二条打开空白工作台。

```sh
python -B -X utf8 tools/research.py --standalone --data examples --open
python -B -X utf8 tools/research.py --standalone --open
```

- 用自己的表时，复制[示例 CSV](../examples/README.md)到单独的本地目录，替换全部示例行。自动读取依赖约定文件名和表头。其他文件名可在“导入数据”中选择。导入后先核对来源、单位和未纳入分析的行。
- 需要项目历史时，按[记录目录](records.md)组织已有文件，用 `--root` 读取。工作台会对照参数卡、实际输入和解析回显。「历史作业」展示已有记录，重新生成页面才能看到后续变化。
- 指定 `--out` 时，选项目和数据目录外尚不存在的 HTML 路径。快照和图表可能含文件路径、参数、笔记及作业号。请保存在授权的本机目录。

[字段和单位](../tools/research_lab/README.md) · [分析工具](analysis.md) · [科学适用范围](methods.md) · [工作流入口](skills.md)
