# 热电后处理脚本

## 1 使用前

以下六个脚本均在本目录。可从项目根用 python tools/flow.py post 脚本名（去掉 .py） --help 查阅，或从脚本绝对路径调用，在专用的空白工作目录中操作副本，先查看 `--help` 与源文件开头。部分脚本按固定文件名保存结果。不得直接在原始计算目录中试跑。数值与绘图依赖见 [requirements.txt](../../../../requirements.txt)。

[计算教程](../../../../docs/workflow.zh-CN.md)包含 EPW、ShengBTE 和输运表的交接方式。输出请选独立的私人目录。迭代上限及温区须来自相应的 CONTROL。

## 2 脚本索引

### 2.1 `parse_epw_mobility.py`

从 EPW 日志按运行和通道解析迁移率。核对解析到的温度、浓度、末轮收敛声明、完整张量和原始行。区分对角化主值、张量分量与平均值。输出可能包含来源路径。[迁移率检查](../references/epw-mobility.md)

### 2.2 `ngrid_gate.py`

汇总 ShengBTE 网格扫描，检查计划档位、温度、失败点、迭代上限及后续反弹。核实本次温区、环境变量和输入格式。脚本采用的数值判据只在对应扫描定义下解释。

### 2.3 `collect_kappa.py`

按指定温度汇总多个计算目录的晶格热导数据。记录截断、网格和求解方法，分开 CONV 与 RTA。出图前人工核实每条上游结果。

### 2.4 `make_control.py`

使用本地 POSCAR、介电和各原子的 Born 电荷生成 ShengBTE CONTROL 候选文本。检查单位、原胞、张量方向、原子顺序、超胞、网格和长程修正。先查看标准输出。

### 2.5 `calc_cij.py`

按 e1 到 e6 的正负应变目录读取 OUTCAR 的应力。核对正负号、kbar 到 GPa 换算、工程剪切和应变幅度。使用前验证结构适用性与残余应力。生成应变候选见[材料工具](../../../../docs/analysis.md)。

### 2.6 `calc_mobility.py`

在三维标量形变势近似下计算电子与空穴的迁移率、弛豫时间。输入正的弹性常数和有效质量幅值，形变势不能为零，温度与步长均须为正。指定尚不存在的输出目录。输出为模型估计，需检查能谷、方向和散射机制。详见[科学范围](../../../../docs/methods.md)。

从项目根运行下面的合成演练。输出目录必须是新路径。

```sh
python -B -X utf8 .dsh/skills/thermoelectric/scripts/calc_mobility.py --C11 100 --E1e 2 --E1h -2 --me 1 --mh 1 --Tmin 300.25 --Tmax 301.25 --dT 0.5 --outdir scratch-mobility
```

温度按十进制步长从下限递增，不越过上限。仅当整步到达时包含上限，单温度产生一行。一次扫描范围最多为 100000 个步长。示例产生 300.25、300.75、301.25 K 三行。用本地工作台的“导入数据”手动选择 `mu_tau_vs_T.csv` 读取两个通道。使用 `--data` 自动读取时，把表复制到单独目录并命名为 `tau.csv`。

## 3 其他入口

[tools/materials.py](../../../../tools/materials.py) 处理应变、刚度矩阵、Born 张量和单带路径。[tools/trace.py](../../../../tools/trace.py) 处理约定十列的标量输运表。[工作台](../../../../tools/research_lab/README.md) 提供拟合、ZT 核算、声子和热导率图。[QE](../../qe/SKILL.md) 包含输入检查、插值对照和输出解析。
