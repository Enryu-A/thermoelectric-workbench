# 分阶段证据和命令

输入 UTF-8 文本，输出 JSON。下面从项目根示范现有副本的检查，按已完成阶段逐条使用。返回 0 只表示所选检查通过，1 表示运行证据不足或条件不满足，2 表示读取、语法或参数失败。逐条检查退出码，不把后一个命令的成功当作前一步的结果。

```powershell
$q = '.dsh/skills/qe/scripts'
python -B -X utf8 "$q/parse_qe.py" case/scf.out --stage scf
python -B -X utf8 "$q/parse_qe.py" case/vc.out --stage vc-relax
python -B -X utf8 "$q/parse_qe.py" case/nscf.out --stage nscf
python -B -X utf8 "$q/parse_qe.py" case/ph.out --stage ph
python -B -X utf8 "$q/parse_qe.py" case/epw1.out --stage epw
```

`--stage` 另接受 `relax`、`bands`。从稳定的完整原始日志或受控副本读取，保留原始摘要和作业号。读时文件变化会拒绝检查；瞬时稳定不能证明作业结束。输出中的 `lines` 为部分字段的绝对行号，`warnings` 中有出现次数与最近行号。报告中标明日志版本、摘取的阶段与未核查项目。

### 如何复查 PW 的两类提示

在 `scf`、`relax` 和 `vc-relax` 中，只有同一电子轮次里的 `c_bands: N eigenvalues not converged` 之后还有更高编号的迭代、SCF 结束记录和相符的收敛声明，解析器才把它记到 `warnings`。检查次数和最后行号。新一轮的收敛不能抵消旧轮失败，末次迭代遗留的告警仍阻断通过。非自洽计算不使用这条例外。

核对末轮 `Forces acting on atoms` 下的原子总力，按序每原子一行、每行三分量。后面的非局域、离子和 SCF 修正等分项不参与取最大值。原字段 `max_abs_force_component_Ry_bohr` 保留全部分量，有最终坐标且存在可动方向时另给出 `max_abs_free_force_component_Ry_bohr`。后者按末态位置的 0/1 标志筛选，未打印标志按三个方向均可动处理，使用前对照输入约束。结构优化缺少完整总力表时看 `force_diagnostic`。保留 SCF 修正提示，小数位舍入为零时查 XML 的单位和实际精度。

## 四步判定

1. **作业和程序结束**。核对调度记录、退出状态、日志末尾、时间和文件不再增长。`pw.x`、`ph.x` 核查 `JOB DONE.`，项目版 EPW 核查 `Total program execution` 及后续 CPU/WALL 计时。异常或拼接时先按运行边界拆分证据，工具只解析最后一个可识别程序横幅。
2. **数值收敛**。SCF 要有本轮收敛与最终能量；[结构优化](relaxation.md) 还要逐步电子收敛、BFGS 终止、力、目标压力和最终结构。非自洽阶段核对 `End of band structure calculation`、k 点和占据。`bands` 和 `nscf` 可能共享输出标记，须检查原输入。声子分 q 和表示逐项核对，看到一个收敛标记只说明至少有一条记录。
3. **物理可信性**。核对 UPF、价电子、结构、磁序、SOC、网格测试、带边、虚频和近似的适用范围。`sampled_gap_eV` 是同一输出行的两能级差。每项结论附文件、行号、单位、作业号和适用判据，缺证据按诊断处理。
4. **下游可用性**。核对 `prefix.save`、XML、晶体坐标、波函数、微扰数据和重启来源。同一模型逐步核实 [EPW 前置](epw.md) 和 [热电验收](../../thermoelectric/references/validation.md)。迁移率、τ、κₑ 和 ZT 仍由热电主流程判定。工具的 `scientific_release` 始终为假。

## 插值检查的交付记录

| 已有数据 | 检查和记录 | 不能替代 |
|---|---|---|
| 同一轮 `.win`、`.eig` | [逐 k 计数](epw.md) 的最少外窗态数、最多冻结态数、失败 k 序号和空窗警告 | 实际坐标、投影及带边验证 |
| `matdyn.x` 与 EPW 原生频率文件 | [声子对照](phonons.md) 的单位来源、q 序、误差上限依据、最大差、均方根差、负频和最差位置 | 独立 DFPT、模对应、电声矩阵及动力学稳定性 |
| 已有两类插值及直接验证点 | [电声衔接](epw.md) 的同态比较、粗细网格分项收敛和末轮证据 | 迁移率或 ZT 放行 |

保留源文件摘要、原输入与日志对应关系。两个新增工具均只读本地文件。退出 0 仍须检查警告，缺独立证据时写明结论范围。

## 使用正在进行的真实算例

只处理已获准的本地快照。优先核对已结束的父阶段和已准备的下一步输入。对正在写的输出只记录进度、告警和缺失项。重启日志中旧的 IBTE 收敛声明不得替代最后一轮同通道的判据。缺末轮结论的重启结果继续暂停放行。不得为配合检查改写、重启、清理或重交用户任务。

完整工具清单见 [入口](../SKILL.md)。输入卡、扫描、绘图和能谱比较各自的参数示例随相应参考页维护。生成 SVG、PDF、PNG 时明确给出新路径，程序拒绝覆盖现有文件。
