# Running the tests

From the repository root, use Python 3.10+ in a clean environment. The workbench itself only needs the standard library. The full test suite uses the [optional numerical dependencies](../requirements.txt).

```sh
python -m pip install -r requirements.txt
python -B -X utf8 -m unittest discover -s tests -v
node --test tests/test_research_web.cjs
```

Use a recent Node.js with the built-in test runner for the JavaScript tests. Node.js is not required to open the workbench. For a small standard-library check run `python -B -I -S -X utf8 tests/test_examples.py`.

## Portable workflow checks

Run the focused checks with the command below. The suite uses temporary directories, synthetic solver excerpts, staged mock executables and synthetic PBS and Slurm responses. The browser exercise uses only a loopback test server. To run only the offline teaching case, use python tools/replay.py ../te-demo in a fresh location. Compare the recorded 500 K point and input digests with the [tutorial](../docs/workflow.md).

~~~sh
python -B -X utf8 -m unittest discover -s tests -p "test_flow*.py" -v
~~~

## Optional browser checks

Install the Python Playwright package and its matching Chromium in a disposable environment. You can point `RESEARCH_BROWSER_PY` to that Python executable when running discovery. Without a configured browser these optional tests may skip. To exercise them explicitly in a browser-enabled interpreter, run the following commands.

```sh
python -B -X utf8 tests/test_research_browser.py --exercise
python -B -X utf8 tests/test_demo_browser.py --exercise
python -B -X utf8 tests/test_flow_browser.py --exercise
```

Browser tests use local HTML, synthetic fixtures and temporary directories. They cover the demo routes, view widths, filtering, convergence, a known transport point and the local workbench. Encoding a video is conditional on browser support.

Run `python -B -X utf8 -m unittest discover -s tests -p test_real_examples.py` to check the local example guards, PDOS columns and mode cross-checks using synthetic inputs. [Local solver recipes](../docs/real.md) are separate, opt-in computations. Reference values are diagnostic only.

Use `python -B -X utf8 -m unittest discover -s tests -p test_epw_assets.py` for the [EPW staging adapter](../docs/epw.md). Synthetic fixtures exercise PH/SCF wavefunction identity, UPF line endings, duplicate q points, XML file indices and destination checks. No external solver starts.

## Rebuild the demo

```sh
python -B -I -S -X utf8 tools/build_demo.py ../synthetic-demo.html
```

Use a new output file. Compare it with [the checked-in demo](../docs/index.html). When code changes affect the demo, inspect the new file and replace the published one only after checking the embedded data, script hash and browser behavior. `test_examples.py` checks byte-for-byte reproducibility. Keep source files in UTF-8 with LF line endings.

测试不需要集群、真实赝势或科研结果。合成数据验证的是程序行为，数值模型的适用性另行判断。建议报告命令、版本、运行数量、跳过项和失败原因。
