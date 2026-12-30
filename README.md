# Thermoelectric Workbench · 热电研究台

[简体中文](README.zh-CN.md) · [Interactive demo](https://dkren821.github.io/thermoelectric-workbench/) · [Quick start](docs/guide.md) · [Releases](https://github.com/dkren821/thermoelectric-workbench/releases) · [MIT](LICENSE)

Inspect a phonon mode, check whether a denser grid still changes mobility, and trace a point on a ZT curve back to its inputs. The workbench builds one self-contained HTML file from the local files you choose.

[![A synthetic two-site crystal in the phonon viewer. Select a mode and rotate the cell.](docs/images/phonons.png)](https://dkren821.github.io/thermoelectric-workbench/#modes)

### Try it in your browser

| Explore | A check you can reproduce |
| --- | --- |
| [Transport and ZT](https://dkren821.github.io/thermoelectric-workbench/#transport) | At 500 K on the default curve, verify a power factor of 4 mW/(m·K²) and ZT of 1. |
| [Convergence](https://dkren821.github.io/thermoelectric-workbench/#scans) | Enter an absolute tolerance of 2, then press **评估**. Compare the last change of 0.36 with the three-level span of 1.26. |
| [Phonons](https://dkren821.github.io/thermoelectric-workbench/#modes) | Switch modes at q = (½, 0, 0), then rotate the cell and compare displacement directions. |
| [Charts](https://dkren821.github.io/thermoelectric-workbench/#charts) | Inspect a DOS point and export the underlying series as CSV. |

The demo uses **synthetic data**. The UI and most technical notes are in Chinese. The [English walkthrough](docs/guide.md) maps the controls and works through the numbers.

### Run locally

Use Python 3.10+ and a browser with JavaScript enabled. The workbench needs only the Python standard library. Download a [source archive](https://github.com/dkren821/thermoelectric-workbench/archive/refs/heads/main.zip) or clone the repository, then run from its root.

```sh
python -B -X utf8 tools/research.py --standalone --data examples --open
```

On Windows, double-click `Start-Workbench.cmd` to open an empty workspace. To see the built-in sample, choose **输运分析 → 载入演示**. Local snapshots can contain file paths and research data. Keep them private.

### What ships

- **Offline workbench** · Compare parameters across runs, inspect saved job states, plot transport data, animate phonons and export figures. [Local records](docs/records.md) · [Data formats](tools/research_lab/README.md)
- **Input preparation** · Inspect 27 stages covering Quantum ESPRESSO, EPW, VASP and ShengBTE. Generate and compare candidate inputs and SHA-256 manifests. [Input examples](examples/README.md)
- **Analysis and workflow guides** · Use the [eight skill guides](docs/skills.md), [QE checks](.dsh/skills/qe/SKILL.md) and [post-processing scripts](.dsh/skills/thermoelectric/scripts/README.md) independently of the UI. Numerical scripts have [additional dependencies](requirements.txt).

```sh
python -B -X utf8 tools/jobkit.py list --brief
python -B -X utf8 tools/jobkit.py show epw-ibte
python -B -X utf8 tools/guide.py pipeline 7.2
```

The tools do not submit jobs. Input templates contain placeholders. You supply your own licensed software, potentials and verified upstream files. A matching manifest establishes file consistency only. See [scientific limits](docs/methods.md) and [third-party notices](THIRD_PARTY_NOTICES.md).

[Testing](tests/README.md) · [Contributing](CONTRIBUTING.md) · [Reporting sensitive issues](SECURITY.md) · [Citation](CITATION.cff)
