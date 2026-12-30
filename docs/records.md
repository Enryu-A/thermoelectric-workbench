# Local run records · 本地记录

Use `--data` for a flat directory of tables. Use `--root` to inspect a local archive organized by material, method and task ID. A short reproducible fixture is defined in [test_research_project.py](../tests/test_research_project.py).

```text
archive/
  Z/
    method/
      run-1/
        TASK.md
        STATUS.md
        03_计算/
          01_当前/
            README.md
        steps/
          01_scf/
            try-001/
              RUN.md
              terminal.json
              input/
                params.json
                scf.in
              output/
                parsed.json
```

Put a short description in `TASK.md` and `RUN.md`. The optional category page at `03_计算/01_当前/README.md` can contain a row like this one.

```text
| [987.example](../../steps/01_scf/try-001/RUN.md) | running | sample |  |
```

For an example comparison, put `{"groups":{"system":{"ecutwfc":50}}}` in `input/params.json`, `ecutwfc=55` in the SYSTEM namelist of `input/scf.in` and `{"end_marker":true,"values":{"ecutwfc_Ry":55}}` in `output/parsed.json`. Use `{"job":"987.example","reported_exit":0}` in `terminal.json`. Both the stale category and the 50/55 discrepancy merit review.

```sh
python -B -X utf8 tools/research.py --root "archive" --open
```

## Import prepared directories · 从计算目录导入

Use [flow.py record](workflow.md) with an explicit list of prepared runs to create a new task in the same format. Each attempt includes the input, planned settings, output diagnostics, original file hashes and an exit code when recorded. The archive retains the names INCAR.in and CONTROL.in for comparison. Keep solver originals separately.

~~~sh
python tools/flow.py record ../runs/first ../runs/second --archive ../archive --material Si --method QE --task cutoff1
python tools/research.py --root ../archive --open
~~~

对已完成的计算目录按参数顺序新建尝试。归档时复核生成输入和清单。原日志、POTCAR、脚本和波函数不复制。生成的输入、报告和摘要仍属私人记录。无回执时不补退出码。对比页可识别本工具单行赋值的 INCAR 和 CONTROL 标量、网格及超胞。其他格式需查原件。

### 如何读这份快照

- “计算记录”从已有任务和运行目录读取内容，“参数对比”用于比较不同尝试。“历史作业”只展示转存分类与回执。另有[独立作业查询](monitor.zh-CN.md)，通过快照或明确启动的本机服务获取。
- 分类页、退出码、引擎结束标志和科学验收各自独立。看到冲突先回到原始记录核实，不要从退出码 0 推断性质可信。
- 路径相对于所选根目录。手动导入不会自动关联到任务。旧快照不会随源目录刷新。文件摘要只能确认与清单一致。
- 只选择获准的最小本地目录。快照内含实际资料，请妥善保管。[完整格式与读取限制](../tools/research_lab/README.md)
