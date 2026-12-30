# Scope of the distribution

The optional [EPW staging adapter](tools/teflow/epw_assets.py) implements the file layout described by the Quantum ESPRESSO developers in [EPW/bin/pp.py, QE 7.5](https://github.com/QEF/q-e/blob/qe-7.5/EPW/bin/pp.py). The upstream script is not distributed here. This independent adapter copies selected files from local run directories and preserves originals. See [the handoff guide](docs/epw.md).

The [MIT license](LICENSE) covers the original work distributed here. The bundled replay data, screenshots and interactive demonstration use synthetic data. The [local recipes](docs/real.md) call independently installed programs. Optional ASE, Phonopy, SciPy and QE dependencies retain their own licenses. The linked PSLibrary silicon potential must be obtained separately under its terms. The repository does not distribute external electronic-structure programs, licensed potentials, solver binaries or research archives.

- The optional numerical and plotting tools import [NumPy](https://numpy.org/) and [Matplotlib](https://matplotlib.org/). Browser tests can use [Playwright](https://playwright.dev/python/) and Chromium. These packages are installed separately and retain their own terms.
- The workflow guides refer to [Quantum ESPRESSO](https://www.quantum-espresso.org/), [EPW](https://docs.epw-code.org/), [Wannier90](https://wannier.org/), [VASP](https://www.vasp.at/), [VASPKIT](https://vaspkit.com/), [Phonopy](https://phonopy.github.io/phonopy/), BoltzTraP and [ShengBTE](https://www.shengbte.org/). These names identify software or file formats. No affiliation or endorsement is implied.
- Obtain programs and data directly from authorized sources. Follow the applicable license and citation instructions for each program, pseudopotential, dataset and method you use. See the [VASP documentation on POTCAR](https://www.vasp.at/wiki/index.php/POTCAR).
- The three-dimensional deformation-potential estimate references [Xi et al. (2012)](https://doi.org/10.1039/C2NR30585B). See [model limits](docs/methods.md).

## Adaptations

- [Phonopy bandplot v2.38.2](https://github.com/phonopy/phonopy/blob/v2.38.2/phonopy/scripts/phonopy_bandplot.py), copyright (C) 2011 Atsushi Togo. The modified reader in [phonopy_band.py](tools/teflow/phonopy_band.py) retains the full BSD notice. It validates segment lengths and branch counts, keeps frequency signs, records units and source hashes, and emits workbench CSV. Include that notice with binary redistributions. [PyYAML](https://github.com/yaml/pyyaml) is an optional, separately installed MIT dependency.
- The local candidate includes the source and regression changes from [PR #1](https://github.com/dkren821/thermoelectric-workbench/pull/1) by joren1666-dev, revision eeedac536308b91102b2ad978c0c851f5cb223f4. It preserves the original decimal exponent in carrier-density conversions and checks DOS energy units.

If you identify a provenance problem, contact the maintainer through the repository with the file path and public reference. Do not post restricted files or private information.
