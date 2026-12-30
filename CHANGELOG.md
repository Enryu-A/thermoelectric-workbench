# Changelog

## 0.2.0

- Prepare inputs, parameter scans and run scripts across 27 stages for Quantum ESPRESSO, EPW, VASP and ShengBTE. Use local execution, PBS or Slurm with a reviewed configuration.
- Import results, trace data to inputs and compare convergence, phonon and transport results. A read-only job monitor separates scheduler observations from program completion and scientific validation.
- Start with the bilingual [calculation tutorial](https://github.com/dkren821/thermoelectric-workbench/blob/v0.2.0/docs/workflow.md) and [中文教程](https://github.com/dkren821/thermoelectric-workbench/blob/v0.2.0/docs/workflow.zh-CN.md). Run the synthetic replay in a new directory. The optional silicon and aluminum examples document their solver and model limits. The EPW example covers data handoff and diagnostics only.
- Thanks to joren1666-dev ([#1](https://github.com/dkren821/thermoelectric-workbench/pull/1)) for density and DOS units, pingan-hub ([#2](https://github.com/dkren821/thermoelectric-workbench/pull/2)) for convergence boundaries, and lunaBack ([#3](https://github.com/dkren821/thermoelectric-workbench/pull/3)) for EPW, input validation and post-processing fixes.

Convergence checks compare decimal readings near the threshold, including each component of vector scans. Kappa comparisons require an exact temperature match. Contradictory EPW density and mobility headers fail validation. Selective dynamics inputs are supported for fully free atoms.

## 0.1.0

First public release.

- Offline HTML workbench for local calculation records, saved job status, parameter comparisons, convergence, phonons and transport.
- Interactive four-view example built from synthetic inputs.
- Input cards and local verification for 27 stages across QE, EPW, VASP and ShengBTE.
- Eight workflow guides, QE checks and focused post-processing tools.
- Examples and tests for scalar transport, strain, elastic averages and electronic response data.

See the [walkthrough](docs/guide.md) and [scientific limitations](docs/methods.md) before interpreting data.
