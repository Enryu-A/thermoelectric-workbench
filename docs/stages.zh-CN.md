# 27 个阶段的输入、命令和验收

[计算教程](workflow.zh-CN.md) · [English](stages.md)

从项目根目录运行。每组前两行生成带占位摘要的合成卡和全新候选目录，可离线试用。最后一行另需真实输出。真实准备时先编辑卡片，用教程中的 bind 和 --assets 绑定实物，选择已验证配置。替换 MAXITER 为 CONTROL 中实际的正整数。目录已存在时换新名字。

上游代表需要的产物。结构已核实时可从静态自洽开始。原胞、电子、力常数也可由兼容的外部计算提供。所有检查均为诊断。

卡片共有 stage 与 assets。pw.x 另需 prefix、species、positions、cell 和 mesh/offset，路径用 path，EPW 粗网格用 origin。VASP 在 tags 填参数，其余阶段按 groups 下的组名填写。下列点分隔表示嵌套键。模板固定值不能重复输入。

## 1. `relax` · 固定晶胞优化

**pw.x** · `relax.in` · 上游 已核实的结构和参数

- 准备 晶胞、赝势、离子算法和力阈值
- 必填 `system.ecutwfc, system.ecutrho, system.occupations, electrons.conv_thr, ions.ion_dynamics, control.forc_conv_thr`
- 固定 `control.calculation=relax, system.ibrav=0`
- 检查产物 最终分数坐标、各原子力
- 人工判断 · 检查残余力与约束，固定晶格不消除应力
- forc_conv_thr 单位为 Ry/Bohr。达到 nstep 上限不代表收敛。

```sh
python tools/flow.py example relax relax.json
python tools/flow.py prepare relax.json --name relax-trial
python tools/flow.py inspect relax runs/relax-trial/run.log
```

## 2. `vc-relax` · 变胞优化

**pw.x** · `vc-relax.in` · 上游 已核实的结构和参数

- 准备 额外指定晶胞动力学与自由度
- 必填 `system.ecutwfc, system.ecutrho, system.occupations, electrons.conv_thr, ions.ion_dynamics, control.forc_conv_thr, cell.cell_dynamics`
- 固定 `control.calculation=vc-relax, system.ibrav=0`
- 检查产物 最终晶格、坐标及应力
- 人工判断 · 核对应力、晶胞自由度与最终静态能
- press 用 kbar。按应力重新测试更高截断，检查晶胞方向。

```sh
python tools/flow.py example vc-relax vc-relax.json
python tools/flow.py prepare vc-relax.json --name vc-relax-trial
python tools/flow.py inspect vc-relax runs/vc-relax-trial/run.log
```

## 3. `scf` · 自洽场

**pw.x** · `scf.in` · 上游 已核实的结构和参数

- 准备 核实后的结构、UPF 与 k 网格
- 必填 `system.ecutwfc, system.ecutrho, system.occupations, electrons.conv_thr`
- 固定 `control.calculation=scf, system.ibrav=0`
- 检查产物 out/PREFIX.save 及总能量 Ry
- 人工判断 · 先做截断与 k 网格收敛，确认占据和自旋
- ecutwfc 和 ecutrho 用 Ry，conv_thr 为全体系阈值。遇到振荡先核查占据、磁态和混合。

```sh
python tools/flow.py example scf scf.json
python tools/flow.py prepare scf.json --name scf-trial
python tools/flow.py inspect scf runs/scf-trial/run.log
```

## 4. `bands` · 高对称路径

**pw.x** · `bands.in` · 上游 scf

- 准备 SCF 密度、结构和路径
- 必填 `system.ecutwfc, system.ecutrho, system.occupations, electrons.conv_thr, system.nbnd`
- 固定 `control.calculation=bands, system.ibrav=0, electrons.startingpot=file`
- 检查产物 .save 中的本征值
- 人工判断 · 按实际原胞定义路径，核对带数与能量零点
- path 每行含三个倒格分数坐标和分段点数。路径带隙只代表已采样的点。

```sh
python tools/flow.py example bands bands.json
python tools/flow.py prepare bands.json --name bands-trial
python tools/flow.py inspect bands runs/bands-trial/run.log
```

## 5. `nscf` · 均匀非自洽网格

**pw.x** · `nscf.in` · 上游 scf

- 准备 SCF 电荷、均匀网格与带数
- 必填 `system.ecutwfc, system.ecutrho, system.occupations, electrons.conv_thr, system.nbnd`
- 固定 `control.calculation=nscf, system.ibrav=0, electrons.startingpot=file`
- 检查产物 均匀网格本征值和波函数
- 人工判断 · 核对能窗、空带和积分网格，不使用线模式
- nbnd 应覆盖所需能量窗。更换结构或赝势须回到 SCF。

```sh
python tools/flow.py example nscf nscf.json
python tools/flow.py prepare nscf.json --name nscf-trial
python tools/flow.py inspect nscf runs/nscf-trial/run.log
```

## 6. `epw-nscf` · EPW 粗 k 网格

**pw.x** · `epw-nscf.in` · 上游 scf

- 准备 SCF 电荷、显式粗网格和足够空带
- 必填 `system.ecutwfc, system.ecutrho, system.occupations, electrons.conv_thr, system.nbnd`
- 固定 `control.calculation=nscf, system.ibrav=0, electrons.startingpot=file, system.nosym=true, system.noinv=true`
- 检查产物 按网格顺序排列的波函数
- 人工判断 · 核对粗网格顺序、对称性关闭及 k/q 相容性
- 本模板用 [0,1) 坐标与等权重。比较实际输出点数和顺序，避免旧对称性约简。

```sh
python tools/flow.py example epw-nscf epw-nscf.json
python tools/flow.py prepare epw-nscf.json --name epw-nscf-trial
python tools/flow.py inspect epw-nscf runs/epw-nscf-trial/run.log
```

## 7. `ph` · 密度泛函微扰

**ph.x** · `ph.in` · 上游 scf

- 准备 SCF 的密度、波函数和 q 网格
- 必填 `inputph.tr2_ph, inputph.fildyn, inputph.fildvscf, inputph.epsil, inputph.nq1, inputph.nq2, inputph.nq3`
- 固定 `inputph.ldisp=true`
- 检查产物 动力学矩阵、势微扰与 phsave
- 人工判断 · 逐 q 和不可约表示核查，金属勿套绝缘体介电设置
- tr2_ph 为微扰阈值。索引缺失时核查分批 q 合并和前缀。

```sh
python tools/flow.py example ph ph.json
python tools/flow.py prepare ph.json --name ph-trial
python tools/flow.py inspect ph runs/ph-trial/run.log
```

## 8. `bands-pp` · 能带整理

**bands.x** · `bands-pp.in` · 上游 bands

- 准备 路径计算的 .save 及 filband
- 必填 `bands.filband`
- 固定 `—`
- 检查产物 带能量与 GNU 绘图表
- 人工判断 · 检查带序与简并，另给经核实的零点
- 保留原始路径顺序。跨不连续路径分段，别用错误连接判断带交叉。

```sh
python tools/flow.py example bands-pp bands-pp.json
python tools/flow.py prepare bands-pp.json --name bands-pp-trial
python tools/flow.py inspect bands-pp runs/bands-pp-trial/run.log
```

## 9. `dos` · 总态密度

**dos.x** · `dos.in` · 上游 nscf

- 准备 均匀 NSCF 结果和积分设置
- 必填 `dos.fildos, dos.deltae`
- 固定 `—`
- 检查产物 总 DOS 与积分 DOS
- 人工判断 · 核对积分、展宽、费米能与自旋列
- deltae 单位 eV。明确能量零点，带单位表头需在首列声明 eV。

```sh
python tools/flow.py example dos dos.json
python tools/flow.py prepare dos.json --name dos-trial
python tools/flow.py inspect dos runs/dos-trial/run.log
```

## 10. `projwfc` · 分波态密度

**projwfc.x** · `projwfc.in` · 上游 nscf

- 准备 含波函数的 NSCF 存档
- 必填 `projwfc.filpdos, projwfc.deltae`
- 固定 `—`
- 检查产物 轨道投影与分波 DOS
- 人工判断 · 核对投影完整性与能量网格，避免重复累加
- deltae 用 eV。逐项检查自旋、原子与轨道索引，勿同时累加 LDOS 与其分量。

```sh
python tools/flow.py example projwfc projwfc.json
python tools/flow.py prepare projwfc.json --name projwfc-trial
python tools/flow.py inspect projwfc runs/projwfc-trial/run.log
```

## 11. `q2r` · 实空间力常数

**q2r.x** · `q2r.in` · 上游 ph

- 准备 完整 dyn 文件组及索引
- 必填 `input.fildyn, input.flfrc, input.zasr`
- 固定 `—`
- 检查产物 实空间力常数 flfrc
- 人工判断 · 保持同一 q 网格与电荷和规则
- fildyn 必须与 ph 一致。若缺对称等价点，复查原始 q 网格与版本。

```sh
python tools/flow.py example q2r q2r.json
python tools/flow.py prepare q2r.json --name q2r-trial
python tools/flow.py inspect q2r runs/q2r-trial/run.log
```

## 12. `matdyn` · 声子色散与振型

**matdyn.x** · `matdyn.in` · 上游 q2r

- 准备 力常数和分段 q 路径
- 必填 `input.flfrc, input.asr, input.flfrq`
- 固定 `input.q_in_band_form=true, input.q_in_cryst_coord=true`
- 检查产物 频率表及可选位移矢量
- 人工判断 · 检查虚频、声学和规则和极性极限，核对振型归一化
- flvec 和 fleig 归一化不同。声子路径导入前核实坐标与频率单位。

```sh
python tools/flow.py example matdyn matdyn.json
python tools/flow.py prepare matdyn.json --name matdyn-trial
python tools/flow.py inspect matdyn runs/matdyn-trial/run.log
```

## 13. `epw-coarse` · 电声粗网格

**epw.x** · `epw-coarse.in` · 上游 epw-nscf, ph

- 准备 显式 NSCF、整理后的势微扰、投影和能窗
- 必填 `inputepw.nbndsub, inputepw.dvscf_dir, inputepw.nk1, inputepw.nk2, inputepw.nk3, inputepw.nq1, inputepw.nq2, inputepw.nq3, inputepw.proj(1), inputepw.dis_win_max, inputepw.dis_froz_max`
- 固定 `inputepw.elph=true, inputepw.epwread=false, inputepw.epwwrite=true, inputepw.wannierize=true, inputepw.scattering=false`
- 检查产物 粗网格矩阵与 Wannier 文件
- 人工判断 · 按安装版本整理微扰，验证 Wannier 能带和声子插值
- 窗口以 eV 给出。若插值偏离 DFT，先复核投影、跳带、冻结窗和能量基准。

```sh
python tools/flow.py example epw-coarse epw-coarse.json
python tools/flow.py prepare epw-coarse.json --name epw-coarse-trial
python tools/flow.py inspect epw-coarse runs/epw-coarse-trial/run.log
```

## 14. `epw-serta` · 自能弛豫时间近似

**epw.x** · `epw-serta.in` · 上游 epw-coarse

- 准备 完整粗网格存档、浓度、温度和细网格
- 必填 `inputepw.nbndsub, inputepw.dvscf_dir, inputepw.nk1, inputepw.nk2, inputepw.nk3, inputepw.nq1, inputepw.nq2, inputepw.nq3, inputepw.nkf1, inputepw.nkf2, inputepw.nkf3, inputepw.nqf1, inputepw.nqf2, inputepw.nqf3, inputepw.ncarrier, inputepw.nstemp, inputepw.temps, inputepw.fsthick, inputepw.degaussw`
- 固定 `inputepw.elph=true, inputepw.epwread=true, inputepw.epwwrite=false, inputepw.wannierize=false, inputepw.scattering=true, inputepw.carrier=true, inputepw.int_mob=false, inputepw.scattering_serta=true, inputepw.iterative_bte=false, inputepw.restart=false, inputepw.selecqread=false`
- 检查产物 分温度的 SERTA 迁移率
- 人工判断 · 核对载流子符号、浓度、展宽及细网格
- ncarrier 按所用 EPW 版本核对正负号和 cm⁻³。比较 fsthick、degaussw 和积分网格。

```sh
python tools/flow.py example epw-serta epw-serta.json
python tools/flow.py prepare epw-serta.json --name epw-serta-trial
python tools/flow.py inspect epw-serta runs/epw-serta-trial/run.log
```

## 15. `epw-ibte` · 迭代输运

**epw.x** · `epw-ibte.in` · 上游 epw-coarse

- 准备 粗网格存档、细网格和迭代上限
- 必填 `inputepw.nbndsub, inputepw.dvscf_dir, inputepw.nk1, inputepw.nk2, inputepw.nk3, inputepw.nq1, inputepw.nq2, inputepw.nq3, inputepw.nkf1, inputepw.nkf2, inputepw.nkf3, inputepw.nqf1, inputepw.nqf2, inputepw.nqf3, inputepw.ncarrier, inputepw.nstemp, inputepw.temps, inputepw.fsthick, inputepw.degaussw, inputepw.mob_maxiter`
- 固定 `inputepw.elph=true, inputepw.epwread=true, inputepw.epwwrite=false, inputepw.wannierize=false, inputepw.scattering=true, inputepw.carrier=true, inputepw.int_mob=false, inputepw.scattering_serta=true, inputepw.iterative_bte=true, inputepw.restart=false, inputepw.selecqread=false`
- 检查产物 迭代迁移率、收敛声明和误差
- 人工判断 · 逐温度和通道检查末轮声明，达到步数上限需复查
- 核对 temps 与 nstemp。只接受本轮相同通道的最终块，不能挪用旧迭代的声明。

```sh
python tools/flow.py example epw-ibte epw-ibte.json
python tools/flow.py prepare epw-ibte.json --name epw-ibte-trial
python tools/flow.py inspect epw-ibte runs/epw-ibte-trial/run.log
```

## 16. `vasp-relax` · VASP 结构优化

**vasp_std** · `INCAR` · 上游 已核实的结构和参数

- 准备 POSCAR、KPOINTS、POTCAR 与 INCAR
- 必填 `ENCUT, EDIFF, ISMEAR, ISTART, IBRION, ISIF, NSW, EDIFFG`
- 固定 `—`
- 检查产物 CONTCAR、力和应力
- 人工判断 · 确认离子和电子收敛，核对晶格约束
- ENCUT、EDIFF 用 eV。负 EDIFFG 表示力阈值 eV/Å，正值使用能量条件。

```sh
python tools/flow.py example vasp-relax vasp-relax.json
python tools/flow.py prepare vasp-relax.json --name vasp-relax-trial
python tools/flow.py inspect vasp-relax runs/vasp-relax-trial/OUTCAR
```

## 17. `vasp-scf` · VASP 静态自洽

**vasp_std** · `INCAR` · 上游 已核实的结构和参数

- 准备 审核过的 POSCAR、势和网格
- 必填 `ENCUT, EDIFF, ISMEAR, ISTART`
- 固定 `ICHARG=2, LCHARG=true, NSW=0`
- 检查产物 CHGCAR、OUTCAR
- 人工判断 · 验证 ENCUT、k 网格、熵项与磁态
- 静态 NSW=0。对照 OUTCAR 的 ENCUT、磁矩与 TOTEN 类型，不能混比自由能和外推能。

```sh
python tools/flow.py example vasp-scf vasp-scf.json
python tools/flow.py prepare vasp-scf.json --name vasp-scf-trial
python tools/flow.py inspect vasp-scf runs/vasp-scf-trial/OUTCAR
```

## 18. `vasp-bands` · VASP 能带

**vasp_std** · `INCAR` · 上游 vasp-scf

- 准备 同结构的 CHGCAR 与路径 KPOINTS
- 必填 `ENCUT, EDIFF, ISMEAR, ISTART`
- 固定 `ICHARG=11, NSW=0, ISYM=0`
- 检查产物 EIGENVAL、可选 PROCAR
- 人工判断 · 核对路径和原胞，从一致的 SCF 取零点
- 固定电荷 ICHARG=11。若 SCF 使用局域轨道修正，复核 LMAXMIX 等重启条件。

```sh
python tools/flow.py example vasp-bands vasp-bands.json
python tools/flow.py prepare vasp-bands.json --name vasp-bands-trial
python tools/flow.py inspect vasp-bands runs/vasp-bands-trial/OUTCAR
```

## 19. `vasp-dos` · VASP 态密度

**vasp_std** · `INCAR` · 上游 vasp-scf

- 准备 CHGCAR、密网格、投影与能量分辨率
- 必填 `ENCUT, EDIFF, ISMEAR, ISTART, LORBIT, NEDOS`
- 固定 `ICHARG=11, NSW=0`
- 检查产物 DOSCAR
- 人工判断 · 检查能窗、投影和自旋通道
- NEDOS 是能量格点数。仅用静态输出，区分每晶胞和单位体积态密度。

```sh
python tools/flow.py example vasp-dos vasp-dos.json
python tools/flow.py prepare vasp-dos.json --name vasp-dos-trial
python tools/flow.py inspect vasp-dos runs/vasp-dos-trial/OUTCAR
```

## 20. `vasp-boltztrap` · 输运能带采样

**vasp_std** · `INCAR` · 上游 vasp-scf

- 准备 CHGCAR、致密均匀 k 网格
- 必填 `ENCUT, EDIFF, ISMEAR, ISTART`
- 固定 `ICHARG=11, NSW=0`
- 检查产物 本征值，经外部转换得到 .trace
- 人工判断 · 检查转换器、能量单位、体积、载流子符号和 τ 口径
- 检查导带覆盖。此阶段只执行 VASP，须另外运行与你的接口兼容的 BoltzTraP。

```sh
python tools/flow.py example vasp-boltztrap vasp-boltztrap.json
python tools/flow.py prepare vasp-boltztrap.json --name vasp-boltztrap-trial
python tools/flow.py inspect vasp-boltztrap runs/vasp-boltztrap-trial/OUTCAR
```

## 21. `vasp-mass` · 带边曲率

**vasp_std** · `INCAR` · 上游 vasp-scf

- 准备 CHGCAR、带边两侧局部直线路径
- 必填 `ENCUT, EDIFF, ISMEAR, ISTART, LORBIT`
- 固定 `ICHARG=11, NSW=0`
- 检查产物 EIGENVAL 及轨道投影
- 人工判断 · 显式选择谷、带、方向与拟合窗口
- 确保极值在窗口内，至少五点且含中心。检查换带、简并和 2π。

```sh
python tools/flow.py example vasp-mass vasp-mass.json
python tools/flow.py prepare vasp-mass.json --name vasp-mass-trial
python tools/flow.py inspect vasp-mass runs/vasp-mass-trial/OUTCAR
```

## 22. `vasp-strain` · 形变势

**vasp_std** · `INCAR` · 上游 vasp-scf

- 准备 成对正负应变晶胞及零应变对照
- 必填 `ENCUT, EDIFF, ISMEAR, ISTART`
- 固定 `ICHARG=2, NSW=0`
- 检查产物 应力、能量和对齐后的带边
- 人工判断 · 追踪同一带边并对齐势能参考，记录应变定义
- 应变用无量纲小数。统一内部弛豫和势能参考，勿混用不同能谷。

```sh
python tools/flow.py example vasp-strain vasp-strain.json
python tools/flow.py prepare vasp-strain.json --name vasp-strain-trial
python tools/flow.py inspect vasp-strain runs/vasp-strain-trial/OUTCAR
```

## 23. `vasp-elastic` · 弹性张量

**vasp_std** · `INCAR` · 上游 vasp-scf

- 准备 平衡结构、差分阶数和应变设置
- 必填 `ENCUT, EDIFF, ISMEAR, ISTART, ISIF, NFREE, NSW`
- 固定 `IBRION=6`
- 检查产物 弹性张量
- 人工判断 · 区分离子弛豫与固定离子张量，核对应力单位
- 核实 OUTCAR 的 kbar 至 GPa 除以 10，按目标 Voigt 约定同时重排行列。

```sh
python tools/flow.py example vasp-elastic vasp-elastic.json
python tools/flow.py prepare vasp-elastic.json --name vasp-elastic-trial
python tools/flow.py inspect vasp-elastic runs/vasp-elastic-trial/OUTCAR
```

## 24. `vasp-born` · Born 电荷

**vasp_std** · `INCAR` · 上游 vasp-scf

- 准备 绝缘原胞和线性响应参数
- 必填 `ENCUT, EDIFF, ISMEAR, ISTART, NSW`
- 固定 `IBRION=8, LEPSILON=true`
- 检查产物 介电张量和 Born 有效电荷
- 人工判断 · 核对绝缘性、原子顺序和张量方向
- 对照接收程序的张量约定，先核电荷和规则。金属需另选适用方法。

```sh
python tools/flow.py example vasp-born vasp-born.json
python tools/flow.py prepare vasp-born.json --name vasp-born-trial
python tools/flow.py inspect vasp-born runs/vasp-born-trial/OUTCAR
```

## 25. `vasp-ifc2` · 二阶力常数

**vasp_std** · `INCAR` · 上游 vasp-scf

- 准备 Phonopy 生成的每个超胞位移
- 必填 `ENCUT, EDIFF, ISMEAR, ISTART, PREC, ISYM`
- 固定 `IBRION=-1, NSW=0, ICHARG=2`
- 检查产物 力，经外部处理得到二阶力常数
- 人工判断 · 每个位移独立运行，检查残余力、超胞与声子稳定性
- 禁止弛豫位移。确认位移顺序、力单位和超胞映射，保留每个输出。

```sh
python tools/flow.py example vasp-ifc2 vasp-ifc2.json
python tools/flow.py prepare vasp-ifc2.json --name vasp-ifc2-trial
python tools/flow.py inspect vasp-ifc2 runs/vasp-ifc2-trial/OUTCAR
```

## 26. `vasp-ifc3` · 三阶力常数

**vasp_std** · `INCAR` · 上游 vasp-scf

- 准备 thirdorder 位移、相互作用截断
- 必填 `ENCUT, EDIFF, ISMEAR, ISTART, PREC, ISYM`
- 固定 `IBRION=-1, NSW=0, ICHARG=2`
- 检查产物 力，经外部处理得到三阶力常数
- 人工判断 · 与二阶计算设置对齐，核对截断和构型顺序
- 缺任一构型先补核。三阶文件首行是块数，不能用它推断超胞。

```sh
python tools/flow.py example vasp-ifc3 vasp-ifc3.json
python tools/flow.py prepare vasp-ifc3.json --name vasp-ifc3-trial
python tools/flow.py inspect vasp-ifc3 runs/vasp-ifc3-trial/OUTCAR
```

## 27. `shengbte` · 晶格热导率

**ShengBTE** · `CONTROL` · 上游 vasp-ifc2, vasp-ifc3

- 准备 二、三阶力常数、CONTROL、可选极性张量
- 必填 `allocations.nelements, allocations.natoms, allocations.ngrid(:), crystal.lfactor, crystal.scell(:), crystal.elements, crystal.types, parameters.scalebroad, flags.nonanalytic, flags.convergence`
- 固定 `—`
- 检查产物 BTE.KappaTensorVsT_CONV
- 人工判断 · 核对 lfactor、scell、温度、步数、截断、展宽与网格
- 晶格以 Å 写入时 lfactor=0.1。达到 maxiter 的行暂停使用，sg 单位含额外长度因子。

```sh
python tools/flow.py example shengbte shengbte.json
python tools/flow.py prepare shengbte.json --name shengbte-trial
python tools/flow.py inspect shengbte runs/shengbte-trial/BTE.KappaTensorVsT_CONV --maxiter MAXITER
```
