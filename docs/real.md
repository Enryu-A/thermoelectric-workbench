# Two small calculations with local solvers

[简体中文](real.zh-CN.md) · [General workflow](workflow.md) · [27 stages](stages.md) · [Monitor](monitor.md)

Run commands from the checkout root and use fresh output directories outside the repository. Save software versions and settings. The repository contains recipes. Obtain solvers and potentials separately. Reference numbers below come from one local single-core test and help check the pipeline, units and file handoffs.

| Goal | Programs | Check |
| --- | --- | --- |
| [Synthetic replay](../examples/mini/README.md) | No solver | SCF tables, transport units, known PF and ZT |
| [Al phonons](#al) | ASE EMT, Phonopy finite displacements | Forces, force constants, dispersion, mesh and unit round trip |
| [Si electrons and phonons](#si) | 11 local QE invocations | Structure, cutoff series, bands, DOS, DFPT, displacements and archive |

<a id="al"></a>
## Finite displacements for aluminium

Install the [optional dependencies](../examples/real/requirements-al.txt) in a separate environment. These versions ran together on Python 3.13. For Windows, create the environment with `py -3.13 -m venv ../te-al-env` and activate with `../te-al-env/Scripts/Activate.ps1`. You can also invoke the environment's `python.exe` directly.

~~~sh
python3.13 -m venv ../te-al-env
. ../te-al-env/bin/activate
python -m pip install -r examples/real/requirements-al.txt
python examples/real/al_phonons.py ../al-report
~~~

The [script](../examples/real/al_phonons.py) minimizes the fcc Al energy per atom over 3.8–4.3 Å. [ASE EMT](https://docs.ase-lib.org/ase/calculators/emt.html) evaluates the forces for positive and negative displacements. [Phonopy](https://phonopy.github.io/phonopy/phonopy-module.html) constructs the force constants. Each segment of Γ–X–Γ–L has 31 samples, including shared endpoints, with distance in Å⁻¹ in the convention without 2π. The main settings are a 4×4×4 supercell and 0.01 Å displacements. Vary each separately and check force drift, translational modes at Γ and the round-trip error for all 279 frequencies.

Open `../al-report/phonons.html` and select Phonopy under 科研图谱 (charts). Trace results to `Al.vasp`, `phonopy.yaml`, `band.yaml` and `analysis/plot.csv`. Versions and file hashes are in `evidence.json`. To import the original data again into a fresh file, run

~~~sh
python tools/flow.py phonopy-band ../al-report/band.yaml ../al-table.csv --frequency-unit THz --distance-unit 1/angstrom
~~~

The equilibrium lattice parameter was about 3.99427 Å. The three X frequencies were 5.63376, 5.63376 and 8.60034 THz. Increasing the cell to 5×5×5 and halving the displacement separately gave maximum differences of 0.00306 and 0.000314 THz. EMT is an empirical model. A sampled path and two sensitivity checks cannot establish stability across the Brillouin zone. This example does not compute thermal conductivity.

<a id="si"></a>
## Silicon electrons, phonons and an offline workbench

### 1. Programs and inputs

Use Python 3.10+ and `python -m pip install -r requirements.txt`. Install Bash, `sha256sum` and a QE distribution with PW, PH and PP. On Linux put the programs on PATH. The Windows test used Git Bash and the [QMatSuite QE 7.5 build](https://github.com/QMatSuite/quantum-espresso-windows-exe/releases/tag/qe-7.5-win-oneapi-msmpi) with its runtime libraries. Follow the distributor's instructions. Check `bash --version` and use one path convention throughout. The tested build archive had SHA-256 `e50ec7368a5b7a964eb5084e0a13464ba2628d4e147c16227e876002ea34fdf7`.

1. Copy [onecore.example.json](../examples/real/onecore.example.json) outside the checkout to `../onecore.json`. Use `cp examples/real/onecore.example.json ../onecore.json` on Linux or `Copy-Item examples/real/onecore.example.json ../onecore.json` in PowerShell. Check all seven executable values. On Windows set each to its local filename such as `D:/qe/bin/pw.exe`. `run_root` resolves relative to the profile, giving `../si-runs` here. Keep the scheduler local, one rank and thread, and an empty launcher.
2. Obtain [Si.pbe-n-rrkjus_psl.1.0.0.UPF](https://pseudopotentials.quantum-espresso.org/upf_files/Si.pbe-n-rrkjus_psl.1.0.0.UPF) from the [QE library](https://pseudopotentials.quantum-espresso.org/legacy_tables/ps-library/si) under its terms. Save the original bytes as `../si-assets/pseudo/Si.upf`. Expect SHA-256 `669fb75395a9d26973b0ea1ce8223bbcb30d3396c5d48bf5e794d1243c52375a`. On mismatch, check the download and line endings. If you change potentials, create a separate research card and reconverge.
3. The [recipe](../examples/real/si_qe.py) takes the lattice and atom order from the [two-site primitive cell](../examples/si/Si.vasp). This fixed structure uses a conventional lattice parameter of 5.43 Å without relaxation. Settings include PBE, a scalar-relativistic potential, fixed occupations for SCF, Γ-centered 4×4×4 k points, `ecutrho=400` Ry and `conv_thr=1e-9`. Choose occupations, magnetism, SOC, relaxation and tolerances separately for your materials using the [general tutorial](workflow.md).

### 2. Choose one route

**Prepare one stage at a time** for review or resumption. Python commands below write new directories or read existing files. Only the Bash lines start local calculations. Stop on failure. Review the exit code, `run.log` and the required products before moving on. Preserve interrupted runs.

~~~sh
python examples/real/si_qe.py cutoff --config ../onecore.json --assets ../si-assets
bash ../si-runs/cutoff/point-001/run.sh
bash ../si-runs/cutoff/point-002/run.sh
bash ../si-runs/cutoff/point-003/run.sh
python tools/flow.py inspect scf ../si-runs/cutoff/point-003/run.log
python examples/real/si_qe.py nscf --config ../onecore.json
bash ../si-runs/nscf/run.sh
python examples/real/si_qe.py dos --config ../onecore.json
bash ../si-runs/dos/run.sh
python examples/real/si_qe.py projwfc --config ../onecore.json
bash ../si-runs/projwfc/run.sh
python examples/real/si_qe.py bands --config ../onecore.json
bash ../si-runs/bands/run.sh
python examples/real/si_qe.py bands-pp --config ../onecore.json
bash ../si-runs/bands-pp/run.sh
python examples/real/si_qe.py phonons --config ../onecore.json
bash ../si-runs/phonons/run.sh
python examples/real/si_qe.py q2r --config ../onecore.json
bash ../si-runs/q2r/run.sh
python examples/real/si_qe.py matdyn --config ../onecore.json
bash ../si-runs/matdyn/run.sh
python examples/real/si_qe.py report --config ../onecore.json --dest ../si-report
~~~

**Run the entire example** only after checking your profile and choosing a new `run_root`. The following command consumes local CPU time. It runs 11 calculations sequentially, stops on failure and produces a report. It accepts only a local profile and never submits to a scheduler. After interruption, verify running processes and `run.status` first, then prepare the next missing step above. To regenerate the report from completed runs use `report` with a new `--dest`.

~~~sh
python examples/real/si_qe.py all --config ../onecore.json --assets ../si-assets --dest ../si-report --execute-local
~~~

### 3. Check each branch

| Inputs and dependencies | Outputs and checks |
| --- | --- |
| `cutoff` at 45, 50 and 55 Ry | Reference energies per primitive cell were −22.82594551, −22.82598524 and −22.82599922 Ry. The last change was about 0.0951 meV per atom for two atoms. The example uses 55 Ry by construction. Validate k, q, cutoffs and the observable separately. |
| 55 Ry `out/si.save` → `nscf` → `dos` and `projwfc` | 6×6×6, 12 bands, tetrahedra. Both used `DeltaE=0.05` eV. The local run gave 539 DOS points and 540 projection points. Two separate plots preserve both grids. Compare projections with column 2 of `si.pdos_tot`, the same-run total DOS. Column 3 is the projected sum. Group atomic LDOS into s and p contributions following the [projwfc specification](https://www.quantum-espresso.org/Doc/INPUT_PROJWFC.html). |
| 55 Ry `out/si.save` → `bands` → `bands-pp` | 12 bands, 61 points on Γ–X–Γ–L, `si.bands.gnu`. Energies keep the original QE zero in eV. This path cannot establish the global band gap. |
| Same SCF → `phonons` → `q2r` → `matdyn` | 2×2×2 q mesh, `tr2_ph=1e-12`, nonpolar Si, crystal ASR. [q2r](https://www.quantum-espresso.org/Doc/INPUT_Q2R.html) reads `si.dyn0` plus three numbered XML files. The tested build produced `si.fc.xml.xml`. The script requires exactly one matching file. |
| `si.freq` and `si.modes` | [QE 7.5 matdyn](https://github.com/QEF/q-e/blob/qe-7.5/PHonon/PH/matdyn.f90#L749-L774) writes three q components and `wq`, followed by signed frequencies in cm⁻¹. Compute distances from the three coordinates only. Multiply by 0.0299792458 for THz and compare the 61×6 frequencies with the mode file. The maximum difference was 1.82×10⁻⁶ THz. Γ optical modes were about 523.19 cm⁻¹. |

### 4. Inspect or troubleshoot

For an optional, separate exercise see [full-grid NSCF and EPW diagnostics](epw.md).

Open `../si-report/workbench.html`. Filter for `q2r` in 作业查询 (jobs), set a tolerance in 收敛分析 (convergence), select either DOS or the bands in 科研图谱 (charts), and switch from three DFPT points to 61 interpolated points in 声子振动 (vibrations). Export SVG, PNG or CSV from charts. `archive` contains inputs and parsed records. `analysis` contains plot inputs. `evidence.json` ties the files to their hashes. Retain `si-runs` for review. Store the local report privately because it contains local paths and log excerpts.

- If an upstream file changed, inspect the original `params.json`, `run.sha256`, `out/si.save` and logs. Preserve the original fingerprints.
- Missing `JOB DONE.`, nonzero exit, incomplete matrix coverage or mismatched frequencies need investigation in the original outputs. For other versions, grids or file formats, start in a separate directory using the general cards.
- These examples do not run EPW, VASP, ShengBTE or remote jobs. Neither example predicts ZT. Research use requires independent validation of the model, convergence, transport conventions and temperature matching.
