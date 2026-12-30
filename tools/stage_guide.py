"""Build a new stage guide from the same catalog, input fields and notes as the CLI."""
from pathlib import Path
import argparse
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "tools"
from .teflow.catalog import catalog


def render(zh=False):
    def loc(cn, en):
        return cn if zh else en
    stages = catalog()
    lines = [loc("# 27 个阶段的输入、命令和验收", "# Inputs, commands and checks for 27 stages"), "",
             loc("[计算教程](workflow.zh-CN.md) · [English](stages.md)",
                 "[Calculation tutorial](workflow.md) · [简体中文](stages.zh-CN.md)"), "",
             loc("从项目根目录运行。每组前两行生成带占位摘要的合成卡和全新候选目录，可离线试用。最后一行另需真实输出。真实准备时先编辑卡片，用教程中的 bind 和 --assets 绑定实物，选择已验证配置。替换 MAXITER 为 CONTROL 中实际的正整数。目录已存在时换新名字。",
                 "Run from the repository root. The first two commands per stage create a synthetic card and fresh candidate with placeholder hashes. The last command needs actual output. For real work edit a separate card, bind files, use --assets as in the tutorial and select a verified profile. Replace MAXITER with the positive integer from CONTROL. Choose fresh names for repeated runs."), "",
             loc("上游代表需要的产物。结构已核实时可从静态自洽开始。原胞、电子、力常数也可由兼容的外部计算提供。所有检查均为诊断。",
                 "Dependencies refer to artifacts. Start at a static SCF if the cell is already validated. Compatible external cells, electronic states or force constants can satisfy dependencies. All checks are diagnostic."), "",
             loc("卡片共有 stage 与 assets。pw.x 另需 prefix、species、positions、cell 和 mesh/offset，路径用 path，EPW 粗网格用 origin。VASP 在 tags 填参数，其余阶段按 groups 下的组名填写。下列点分隔表示嵌套键。模板固定值不能重复输入。",
                 "Every card contains stage and assets. pw.x needs prefix, species, positions, cell and mesh/offset, using path for bands and origin for EPW coarse sampling. VASP uses tags. Other stages use groups. Dotted names below denote nested keys. Do not duplicate fixed values."), ""]
    for i, (key, info) in enumerate(stages.items(), 1):
        kind = info["exe"]
        log = "OUTCAR" if kind == "vasp_std" else "run.log"
        suffix = ""
        if kind == "ShengBTE":
            log, suffix = "BTE.KappaTensorVsT_CONV", " --maxiter MAXITER"
        upstream = ", ".join(info["needs"]) or loc("已核实的结构和参数", "validated structure and parameters")
        required = ", ".join(info["required"])
        fixed = ", ".join(f"{k}={str(v).lower()}" for k, v in info["fixed"].items()) or "—"
        title = info["zh" if zh else "en"]
        check = info["check_zh" if zh else "check_en"]
        requirements = info["input_zh" if zh else "requirements"]
        out = info["output_zh" if zh else "output"]
        lines.extend([f"## {i}. `{key}` · {title}", "",
                      f"**{kind}** · `{info['input']}` · {loc('上游', 'Upstream')} {upstream}", "",
                      f"- {loc('准备', 'Supply')} {requirements}",
                      f"- {loc('必填', 'Required')} `{required}`",
                      f"- {loc('固定', 'Fixed')} `{fixed}`",
                      f"- {loc('检查产物', 'Inspect')} {out}",
                      f"- {loc('人工判断', 'Review')} · {check}",
                      f"- {info['note_zh' if zh else 'note_en']}", "", "```sh",
                      f"python tools/flow.py example {key} {key}.json",
                      f"python tools/flow.py prepare {key}.json --name {key}-trial",
                      f"python tools/flow.py inspect {key} runs/{key}-trial/{log}{suffix}",
                      "```", ""])
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--zh",action="store_true")
    args = parser.parse_args()
    with args.output.open("x",encoding="utf-8",newline="\n") as out:
        out.write(render(args.zh))
