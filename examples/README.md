# Example inputs · 输入示例

[Local calculations with ASE, Phonopy and QE](../docs/real.md) · [铝和硅本地实算](../docs/real.zh-CN.md)

## Synthetic inputs · 合成示例

[Full synthetic replay · 合成回放](mini/README.md) · [Si SCF draft · 硅输入草稿](si/README.md) · [27 stages](../docs/stages.md)

These files are deliberately small. No file contains measured data or a completed electronic-structure calculation.

| File | Use |
| --- | --- |
| [transport.csv](transport.csv) | Recompute three ZT points at fixed density. At 500 K, ZT = 1. |
| [convergence.csv](convergence.csv) | Four grid levels with explicit coverage. Try absolute tolerances of 2 and 1. |
| [demo.dyn1.xml](demo.dyn1.xml) | A synthetic two-site cell, one q point, six illustrative modes. |
| [BTE.KappaTensorVsT_CONV](BTE.KappaTensorVsT_CONV) | Three temperature rows for the lattice conductivity chart. |
| [scf.json](scf.json) and [vasp-scf.json](vasp-scf.json) | Candidate input cards with deliberately invalid all-zero dependency digests. |
| [trace.txt](trace.txt), [cubic.vasp](cubic.vasp) and [elastic.csv](elastic.csv) | Local [conversion and analysis exercises](../docs/analysis.md). |

## Build a candidate

From the repository root, choose new output paths for every run.

```sh
python -B -X utf8 tools/jobkit.py list --brief
python -B -X utf8 tools/jobkit.py show epw-ibte
python -B -X utf8 tools/jobkit.py card epw-ibte draft.json
python -B -X utf8 tools/jobkit.py build examples/scf.json trial-scf
python -B -X utf8 tools/jobkit.py check examples/scf.json trial-scf
python -B -X utf8 tools/jobkit.py build examples/vasp-scf.json trial-vasp
```

The SCF example writes `scf.in`, `params.json`, `payload.sha256` and `manifest.sha256`. A result of `candidate = matched` means the generated files match the card. Expect `asset_bytes_checked`, `submitted` and `scientific_release` to be false with the bundled inputs. A blank card from `card` still needs editing.

For a real comparison, prepare a separate reviewed card. Place the required upstream files in a different folder using the paths declared under `assets` and supply their SHA-256 values in the card. Pass `--assets path-to-dependencies` to `check`. The synthetic cards cannot pass this additional check. Keep licensed files and upstream data out of version control.

## 中文提示

`list` 查看 27 个阶段，`show` 查单项约束，`card` 写入新的待填卡，`build` 在新目录生成候选，`check` 按同一张卡重建并核对。实物目录由 `--assets` 单独给出，不能把上游文件塞进候选目录。构建失败时检查提示，保留旧目录，改用新路径重试。示例中的物种 X、零摘要和数值均为教学占位。软件版本、物种、赝势、收敛性和实际运行条件仍需独立检查。

[Input formats](../.dsh/skills/thermoelectric/templates/README.md) · [Local walkthrough](../docs/guide.md) · [中文教程](../docs/guide.zh-CN.md)
