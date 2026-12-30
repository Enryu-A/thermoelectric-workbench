# Walk through a thermoelectric calculation

[简体中文](guide.zh-CN.md) · [Home](../README.md) · [Open the synthetic demo](https://dkren821.github.io/thermoelectric-workbench/)

See the [calculation tutorial](workflow.md) for inputs, execution and post-processing, and the [monitor guide](monitor.md) for the dedicated read-only jobs page. The local **计算流程** view exports a blank card for each stage. **历史作业** shows archived evidence.

All numbers on this page are synthetic. The online demo has four views. The local app also reads your own files and saved run records.

## 1. Recalculate one point

Open [Transport](https://dkren821.github.io/thermoelectric-workbench/#transport). Keep **ZT** as the metric and **温度 K** (temperature) as the horizontal axis. The initial curve selects the xx direction, electron channel, and a density of 10¹⁹ cm⁻³. Select the point at 500 K.

| Quantity | Value |
| --- | --- |
| Seebeck coefficient S | −200 µV/K = −0.0002 V/K |
| Electrical conductivity σ | 100,000 S/m |
| Power factor S²σ | 0.004 W/(m·K²) |
| Electronic thermal conductivity at zero current | 0.8 W/(m·K) |
| Lattice thermal conductivity | 1.2 W/(m·K) |

The total is 2 W/(m·K). Multiplying the power factor by 500 K and dividing by this total gives **ZT = 1**. Compare the 500 K row in [transport.csv](../examples/transport.csv). The built-in sample also contains deliberately inconsistent rows so you can see why a point was excluded.

[![Default temperature sweep and fixed conditions](images/transport.png)](https://dkren821.github.io/thermoelectric-workbench/#transport)

## 2. Change the tolerance

Open [Convergence](https://dkren821.github.io/thermoelectric-workbench/#scans). Select **绝对差** (absolute difference), enter **2** under **容差** and press **评估**. The first series ends at 178.74, 179.64 and 180 cm²/(V·s). The final step changes by 0.36. The span between the first and last of those three is 1.26. With a tolerance of 1 the final step alone looks acceptable, but the span fails. Try both values.

[![A four-level synthetic convergence scan with tolerance 2](images/convergence.png)](https://dkren821.github.io/thermoelectric-workbench/#scans)

A threshold describes one specified observable, method and set of conditions. Check the other temperatures, directions, carrier channels and relevant numerical settings separately.

## 3. Inspect vibrations and charts

Open [Phonons](https://dkren821.github.io/thermoelectric-workbench/#modes). Pick a mode under **模式**, drag the crystal to rotate it, and select **播放** to animate the displacement. **复位** resets the view. The two-site cell illustrates the phase change across neighboring cells along x. The on-screen speed and amplitude are display settings.

Open [Charts](https://dkren821.github.io/thermoelectric-workbench/#charts) and move over the density of states. Click a point to keep the readout. **来源** shows source information. The SVG, PNG and CSV buttons export a figure or its data.

## 4. Work offline

From the repository root, run the following command. The generated HTML opens locally.

```sh
python -B -X utf8 tools/research.py --standalone --data examples --open
```

The [examples](../examples/README.md) folder contains a smaller series than the live demo. The local program scans recognized names such as `transport.csv`, `convergence.csv`, `mass.csv` and `strain.csv`. Use **导入数据** to select additional files in memory. For project history, follow the [record layout](records.md) and supply `--root` instead of `--standalone`.

The app reads a snapshot. Re-run the command to pick up file changes. A snapshot may include paths, notes, job IDs and data. Keep it in a private location. Use only the fixed demo builder for public examples.

[Analysis recipes](analysis.md) · [Scientific scope](methods.md) · [Input cards](../examples/README.md) · [Full local guide in Chinese](../tools/research_lab/README.md)
