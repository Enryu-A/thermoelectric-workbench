# Quantum ESPRESSO 与 EPW 参考入口

本组说明覆盖特定的本地文件格式。先确认实际二进制版本、编译方式和输出横幅，再查对应版本的官方说明。示例中的选项、默认值和程序标记不能直接推广到其他版本。

| 需要核实 | 参考资料 |
| --- | --- |
| 晶胞、能量单位、占据、磁性与 k 点 | [pw.x 输入](https://www.quantum-espresso.org/Doc/INPUT_PW.html) |
| DFPT 网格、介电与微扰 | [ph.x 输入](https://www.quantum-espresso.org/Doc/INPUT_PH.html) |
| 力常数与频率插值 | [q2r.x](https://www.quantum-espresso.org/Doc/INPUT_Q2R.html) · [matdyn.x](https://www.quantum-espresso.org/Doc/INPUT_MATDYN.html) |
| 态密度与投影 | [dos.x](https://www.quantum-espresso.org/Doc/INPUT_DOS.html) · [projwfc.x](https://www.quantum-espresso.org/Doc/INPUT_PROJWFC.html) |
| EPW 网格、能窗、输运和重启 | [EPW 输入定义](https://docs.epw-code.org/Inputs/Inputs.html) |

伪势来源、授权、相对论类型、版本和文件摘要应单独登记。工具不附带伪势或上游可执行文件。保留原始输入、手册版本及复查日期，发现版本不符时先缩小结论范围。
