# From a crystal structure to thermoelectric properties

[简体中文](workflow.zh-CN.md) · [Quick start](../README.md) · [All 27 stages](stages.md) · [Job monitoring](monitor.md) · [Plotting walkthrough](guide.md)

Start with §2 to try the complete offline exercise without a cluster. For research, define the observable and acceptable uncertainty first. Use §3 to choose a route. The [stage reference](stages.md) lists required parameters, fixed settings, dependencies, commands, result files and common failures for each stage. You can start with verified artifacts from a compatible external calculation.

For an end-to-end local solver run, follow [the Al and Si recipes](real.md). They include fixed inputs, expected outputs and resumption instructions.

For full-grid NSCF, PH perturbation files and a failed EPW run, follow the [QE to EPW handoff](epw.md).

## 1. Installation and layout

Use Python 3.10 or newer. Run commands from the checkout root unless instructed otherwise. Substitute the interpreter from your virtual environment for `python`. Paths starting with `../` point outside the checkout. Choose fresh names for new outputs.

| Platform | Create environment | Activate |
| --- | --- | --- |
| Windows PowerShell | `py -3 -m venv .venv` | `.\.venv\Scripts\Activate.ps1` or use `.\.venv\Scripts\python.exe` directly |
| Linux / WSL | `python3 -m venv .venv` | `. .venv/bin/activate` |

~~~sh
python -m pip install -r requirements.txt
python tools/flow.py plan
python tools/flow.py doctor --config config/local.example.json
~~~

Basic input generation, the offline viewer and the monitor use the standard library. Structure and numerical utilities use NumPy, some plotting scripts require Matplotlib and Phonopy YAML import requires PyYAML. On a matching platform with network access, `python -m pip download -r requirements.txt -d ../wheels` prepares packages for offline installation. Transfer them under site policy, then run `python -m pip install --no-index --find-links ../wheels -r requirements.txt`. The doctor checks command resolution on the current host. Engines outside your chosen route may be absent.

| Directory or file | Purpose |
| --- | --- |
| `tools/flow.py` and `tools/teflow/` | CLI, settings, dependencies, run scripts, diagnostics and scheduler adapters |
| `tools/jobkit.py` and `tools/_inputs.py` | Existing input engine and manifests. The original commands still work |
| `tools/research.py` and `tools/research_lab/` | Archives, charts, phonon modes, transport and HTML generation |
| `.dsh/skills/` | [Calculation notes](skills.md), templates and processing scripts. No chat client is required |
| `config/`, `examples/`, `docs/` and `tests/` | Profiles, example inputs, synthetic data, guides and regression tests |

## 2. Reproduce a small case offline

~~~sh
python tools/replay.py ../te-demo --open
~~~

This exercises structure import, input generation, log parsing, archiving, scheduler response parsing and plotting. No solver runs. The two-atom cell in `examples/mini/cell.vasp`, energies, transport values and accompanying mode XML are synthetic fixtures. They carry no claim about a real compound.

1. Inspect `../te-demo/cutoff/point-001/scf.in`. The three wavefunction cutoffs are 35, 40 and 45 Ry. The artificial total energies in `run.log` are −10, −10.005 and −10.0052 Ry. The last change of 0.0002 Ry per cell is about 1.36 meV per atom. Also examine the span across all three levels.
2. Open `workbench.html`. In **参数对比** (parameter comparison), select two attempts. Compare `ecutwfc` in the plan, actual input and program echo. In **作业查询** (jobs), filter the simulated queue by state.
3. At 500 K, use the middle density. Divide 0.001 carriers per cell by 55.30964718756183 Å³ and multiply by 10²⁴ to get about 1.8080×10¹⁹ cm⁻³. S = −200 µV/K and σ = 10⁵ S/m give PF = 0.004 W/(m·K²). With κₑ = 0.8 and κₗ = 1.2 W/(m·K), ZT = 0.004×500/(0.8+1.2) = 1. The [fixed web demo](guide.md) uses a different volume and density.
4. Inspect tables under `analysis/`, archived inputs and reports under `archive/` and source hashes in `evidence.json`. Paths and timestamps can vary. Compare the physical checkpoints and source identities. A digest confirms byte identity only.

## 3. Choose a route and install external engines

| Goal | Stages and artifacts | Research decisions |
| --- | --- | --- |
| Geometry and electrons | Test settings → relax or vc-relax → static scf → bands + bands-pp or nscf + dos / projwfc. Corresponding VASP routes are also available | Functional, magnetism, SOC, occupations, pseudopotentials, energy reference and gap |
| Dynamical stability | scf → ph → q2r → matdyn, or displaced VASP forces → Phonopy | q mesh, supercell, polar correction, acoustic sum rule and imaginary modes |
| Electron–phonon coupling and mobility | scf → epw-nscf and ph → epw-coarse → epw-serta or epw-ibte | Projections, windows, band interpolation, T, charge sign and density, fine meshes and broadening |
| Lattice conductivity | vasp-ifc2 and vasp-ifc3, plus vasp-born if polar → external IFC preparation → shengbte | Supercell, interaction cutoff, atom order, grid and iterative convergence |
| Thermoelectric performance | Dense bands → external transport solver → matched τ and κₗ → PF and ZT | Scattering, tensor directions, open-circuit convention and validity range |

- **QE and EPW.** Choose compatible MPI, numerical libraries, QE, EPW and Wannier90 builds or site modules on Linux. Check the required `pw.x`, `ph.x`, `q2r.x`, `matdyn.x`, `bands.x`, `dos.x`, `projwfc.x` and `epw.x` on a compute node. Record versions, build options and potential sources. Check your installed versions against [PW](https://www.quantum-espresso.org/Doc/INPUT_PW.html), [PH](https://www.quantum-espresso.org/Doc/INPUT_PH.html) and [EPW](https://docs.epw-code.org/doc/Inputs.html) input references.
- **VASP.** Obtain an authorized executable and POTCAR datasets in POSCAR species order. You can map `vasp_std` to a trusted site wrapper. Verify spin, SOC, version and parallel build. Consult [POSCAR](https://vasp.at/wiki/POSCAR), [EIGENVAL](https://www.vasp.at/wiki/index.php/EIGENVAL) and [DOSCAR](https://www.vasp.at/wiki/index.php/DOSCAR). Keep potentials private.
- **Phonons and heat transport.** Install [Phonopy](https://phonopy.github.io/phonopy/output-files.html), a third-order force-constant tool and [ShengBTE](https://www.shengbte.org/documentation) as needed. Use site modules or compatible MPI and library builds. Check IFC formats, units and coordinate conventions. External tools handle displacements, fitting and solving. Converting existing `band.yaml` files only needs the YAML reader.
- **Across machines.** Prepare inputs, check jobs and plot on Windows. Execution needs Bash and `sha256sum`. Use Linux, WSL or an authorized compute node with a writable run directory. Preserve LF and file name case during transfer. Verify the actual builds together before production.

## 4. Start from a structure

Use [the Si structure and input](../examples/si) as a starting point. Its lattice, cutoff and k mesh are illustrative. No real solver output is supplied. Place an authorized pseudopotential at `../assets/pseudo/Si.upf`. Check valence, relativistic treatment, functional and recommended cutoffs.

~~~sh
python tools/flow.py plan scf
python tools/flow.py structure examples/si/scf.json examples/si/Si.vasp ../si-cell.json
python tools/flow.py bind ../si-cell.json ../assets ../si-bound.json
python tools/flow.py prepare ../si-bound.json --config config/local.example.json --root ../runs --name si-scf --assets ../assets
python tools/flow.py post check_qe_input ../runs/si-scf/scf.in --upf-dir ../runs/si-scf/pseudo
~~~

`structure` accepts VASP 5 species labels, one positive scale factor and Direct fractional coordinates. Lattice vectors are rows in Å. Match the species order, masses and UPF assignments. Convert other formats with a trusted structure tool first. Check symmetry, cell transformations, disorder and constraints separately. See `python tools/flow.py post materials --help` for structure, Born and band-edge helpers.

- `card STAGE FILE` creates a blank card. `example STAGE FILE` creates a synthetic card. Replace all fictitious species, meshes, cells, band counts and upstream lists. Cards downloaded from the workflow page use the same format. Zero hashes are for offline drafts only.
- Keys under `assets` are run-relative names. `bind` fills missing hashes for listed files. Add `--include CHGCAR` for another file or `--tree out/si.save` to enumerate a selected directory. Use only regular files required for this stage. If a nonzero digest changes, investigate before creating a new card. `--assets` verifies and copies the files into **each** run, so budget disk space for the entire sweep. Large files may instead be staged against the manifests at the destination.
- `prepare` writes the engine input, `params.json`, `run.json`, manifests and `run.sh`. Without `--assets`, stage the dependencies separately. Check the upstream geometry, accuracy, version and model even if every digest matches.

For a prepared QE relaxation, check the final electronic and ionic convergence, forces, stress and atom order before transferring the structure. The fixed-cell route uses the original lattice. Variable-cell relaxation uses the complete final geometry block. Explicit Å, bohr and fractional positions are supported. Review alat, constraints and atom reordering manually and preserve original constraints.

~~~sh
python tools/flow.py relaxed ../runs/opt ../final.vasp --verified-geometry
python tools/flow.py structure examples/si/scf.json ../final.vasp ../final-scf.json
~~~

### Generate a VASP structure and k points

Start with a supported input structure or a reviewed CONTCAR. Generate POSCAR, KPOINTS and a structure manifest. Use `gamma` or `mp` for regular meshes. Each line segment has two reciprocal fractional endpoints. `--points` includes both endpoints. Replace the illustrative path according to cell symmetry. See [KPOINTS](https://vasp.at/wiki/index.php/KPOINTS).

~~~sh
python tools/flow.py vasp-inputs examples/si/Si.vasp ../vasp-assets --mesh 6 6 6 --center gamma
python tools/flow.py vasp-inputs examples/si/Si.vasp ../path-assets --path examples/mini/path.json --points 41
~~~

Place an authorized POTCAR in matching species order in the new `../vasp-assets`. Generate and edit an `example vasp-scf` card. Use the same `bind` and `prepare --assets` steps to generate INCAR and the full run. Add CHGCAR for fixed-charge paths. Only a trailing blank line and an all-zero velocity block may be discarded for static use. Nonzero velocities and selective constraints require separate handling.

### Configure and run

Copy [local](../config/local.example.json), [PBS](../config/pbs.example.json) or [Slurm](../config/slurm.example.json) to `../station.local.json` outside version control. Set `scheduler`, `executables`, `launcher`, `environment`, `run_root`, `queue`, `nodes`, `ranks`, `threads`, `walltime` and `memory_mb` as described in the [profile reference](monitor.md). Relative profile paths resolve from the profile. CLI `--root` resolves from the current directory and overrides the template. Match MPI to the launcher. Use a trusted wrapper for module setup. Keep credentials out of the environment block.

~~~sh
python tools/flow.py prepare ../si-bound.json --config ../station.local.json --root ../runs --name si-test2 --assets ../assets
~~~

Verify the target host, inputs, allocations, authorization, earlier receipts and active jobs. The tool prepares a directory. When ready, **change to that run directory on the execution host** and choose only the matching command below. These actions consume real resources.

| Profile | Manual action | Retain |
| --- | --- | --- |
| local | `bash run.sh` | `run.started/`, `run.log` and `run.status` |
| PBS | `qsub run.sh` | Submission receipt, ID and scheduler output |
| Slurm | `sbatch run.sh` | Submission receipt, ID and scheduler output |

The script checks manifests and creates `run.started` exclusively. After an interruption or ambiguous receipt, query first and preserve the directory. Use a fresh directory for a justified retry. `ssh_host` is for [read-only monitoring](monitor.md). File transfer and submission remain separate.

## 5. Convergence and relaxation

Start with one representative structure. Scan `ecutwfc`, `ecutrho` in Ry, `ENCUT` in eV and the k grid separately. Hold smearing, occupations, symmetry, functional, pseudopotentials and other settings fixed. Three levels below illustrate the procedure.

~~~sh
python tools/flow.py sweep ../si-bound.json --root ../runs --name si-cut --axis ecutwfc --levels 35 40 45 --assets ../assets
~~~

Each point is independent. Run each approved case as in §4, wait for stable outputs and then collect.

~~~sh
mkdir ../analysis
python tools/flow.py collect ../runs/si-cut ../analysis/convergence.csv
python tools/flow.py inspect scf ../runs/si-cut/point-003/run.log --out ../si-check.json
python tools/flow.py post qe_convergence --help
~~~

`collect` handles static QE scf total energies and VASP vasp-scf TOTEN. Missing or failed points remain visible. CSV energy is per cell in the original unit. Confirm the same cell and atom count before comparing meV per atom. `qe_convergence` can pair inputs with outputs and apply a per-atom tolerance. Set the tolerance from your target accuracy. Check the span of the last three levels, relevant forces, stress and band edges. Relax using the selected settings. Verify electronic and ionic stopping criteria, maximum force, stress and final atom order. Carry the final lattice and positions into a fresh static calculation and recheck sensitive parameters.

The `k`, `q`, `nkf`, `nqf` and `ngrid` shortcuts create cubic n×n×n meshes. Set three separate dimensions manually for slabs or anisotropic systems and test vacuum convergence where relevant. Scan `q` for ph, `nkf`, `nqf` and `degaussw` for EPW, and `ngrid` and `scalebroad` for ShengBTE. Compare frequencies, mobility and conductivity as appropriate. Retain missing planned levels. Use the [convergence.csv](../examples/convergence.csv) schema to import other observables.

## 6. Pass artifacts between stages

### QE and EPW

1. Keep the static `out/prefix.save` tree. Specify the path in the reciprocal basis of the same cell and note discontinuities. DOS needs a separate dense nscf with sufficient empty bands. Use independent copies of the required artifacts for each downstream branch, keeping prefix and outdir consistent. Verify `bands-pp`, `dos` and `projwfc` outputs, energy zero, eV units and state normalization.
2. Run `ph` against the static result and retain the full dynamical matrix set. EPW additionally needs matching perturbation potentials, modes and indices. Verify the q mesh and files for `q2r`, then use [matdyn](https://www.quantum-espresso.org/Doc/INPUT_MATDYN.html) for frequencies and eigenvectors. Preserve negative frequencies. Check cutoffs, q convergence, the acoustic sum rule and polar corrections before interpreting a near-Γ soft mode.
3. `epw-nscf` needs a compatible explicit coarse grid and enough empty bands. Arrange electronic, phonon and perturbation artifacts for the exact installed version. Use `post check_qe_epw` to compare inputs, `post check_wannier_windows` and `post compare_wannier` to check windows and interpolation. Compare the assumptions of SERTA and iterative BTE. Vary fine grids, broadening and energy window independently.

~~~sh
python tools/flow.py plan epw-ibte
python tools/flow.py post check_qe_epw --help
python tools/flow.py post check_wannier_windows --help
python tools/flow.py post parse_epw_mobility --help
python tools/flow.py inspect epw-ibte ../runs/ibte/run.log
~~~

Check convergence separately at each temperature, carrier type and concentration. One converged channel, a program end or a printed mobility cannot establish convergence for the whole run. A transport time cannot be read directly from mobility or a linewidth.

### VASP, Phonopy and ShengBTE

After `vasp-relax`, check CONTCAR and OUTCAR and perform a final static calculation. Fixed-charge bands or DOS require a compatible CHGCAR. `vasp-boltztrap` prepares a dense band calculation. Use the appropriate external transport program for the next step. The following commands assume verified inputs. Replace the illustrative zero and band selection. Keep each `plot.csv` in its own directory.

~~~sh
mkdir ../dos
mkdir ../bands
python tools/flow.py vasp-dos ../runs/dos/DOSCAR ../dos/plot.csv --reference fermi
python tools/flow.py vasp-bands ../runs/bands/EIGENVAL ../bands/plot.csv --cell ../assets/POSCAR --first 1 --last 6 --zero-ev 0
python tools/flow.py mass ../runs/mass/EIGENVAL ../analysis/mass.csv --cell ../assets/POSCAR --first 1 --center 3 --last 5 --band 2 --direction xx --material Si --model m1 --carrier n --verified-band
python tools/flow.py phonopy-band examples/mini/band.yaml ../analysis/plot.csv --frequency-unit THz --distance-unit relative
~~~

The mass conversion expects one spin channel and a straight segment around the same extremum. Inspect crossings, ordering and fit interval before asserting `--verified-band`. For strain, elasticity and deformation potentials see `post calc_cij` and `post calc_mobility` with `--help`. Check units and applicability to your material.

For finite displacements, prepare independent static force calculations. Check displacement IDs, atom order, residual forces and symmetry before external reconstruction of second- and third-order force constants. Polar materials require dielectric and Born tensors in the same primitive basis. Compare the CONTROL draft with `post make_control`. Pair the `shengbte` stage with FORCE_CONSTANTS_2ND and FORCE_CONSTANTS_3RD. Keep iterative and RTA data separate. Replace 50 with the actual iteration cap from CONTROL.

~~~sh
python tools/flow.py post make_control --help
python tools/flow.py inspect shengbte ../runs/bte/BTE.KappaTensorVsT_CONV --maxiter 50
python tools/flow.py post collect_kappa --help
python tools/flow.py post ngrid_gate --help
~~~

A CONV table proves that data were written. Check iteration caps and expected temperatures, energy conservation, supercell, third-order cutoff, grid and broadening. Do not substitute an RTA or mean-free-path-resolved table for the iterative conductivity.

For existing **RTA** mode contributions the following example groups equal frequencies, keeps zero and accumulates in frequency order. Each row represents a contribution with q weights and volume normalization already applied. Columns are THz, xx, yy, zz and the diagonal average in W/(m·K). `--verified-weights` records your check. The code checks the mean of each row and all three final diagonals against an independent RTA table at the exact temperature. Four synthetic rows yield three frequencies ending at 1, 1.2 and 1.4 W/(m·K). Some older extractors zeroed every mode at the first q point. Check optical contributions, multiplicity and normalization. Keep these results separate from CONV.

~~~sh
mkdir ../rta
python tools/flow.py kappa-modes examples/mini/thermal_conductivity_freq.dat ../rta/plot.csv --rta examples/mini/BTE.KappaTensorVsT_RTA --temperature 500 --rel-tol 0.001 --verified-weights
python tools/research.py --standalone --data ../rta --open
~~~

## 7. Thermoelectric analysis, provenance and figures

Use a separate `../mini-results` for the synthetic data from §2. Keep these files separate from your research.

~~~sh
mkdir ../mini-results
python tools/flow.py combine examples/trace.txt ../mini-results/transport.csv --tau examples/mini/tau.csv --conv examples/mini/BTE.KappaTensorVsT_CONV --maxiter 50 --volume-a3 55.30964718756183 --positive-means p --carrier n --material Synthetic --model TestOnly --verified-scalar
python tools/research.py --standalone --data ../mini-results --open
~~~

Use the [specified legacy ten-column trace](analysis.md). Confirm the sign of N and the normalization cell. Provide `T_K,carrier,tau_fs,evidence` or the bundled deformation-potential script's `mu_tau_vs_T.csv`. Temperatures must match exactly. There is no interpolation. `--verified-scalar` asserts that scalar transport, the chosen τ and a diagonal average of the lattice tensor are appropriate. For anisotropic materials, use a tensor treatment and import the resulting directional components.

- Multiply σ/τ and κ₀/τ by τ(fs)×10⁻¹⁵. S is in V/K. PF = S²σ. For closed-circuit κ₀ only, compute κₑ = κ₀ − PF·T. Do not subtract a second time from an open-circuit value.
- ZT = PF·T/(κₑ+κₗ), with conductivities in W/(m·K). Convert displayed PF from mW/(m·K²) back to W/(m·K²). Match T, density, structure, direction, scattering assumptions and uncertainties. Avoid combining unrelated optima.

### Import your own runs

~~~sh
python tools/flow.py record ../runs/si-cut/point-001 ../runs/si-cut/point-002 ../runs/si-cut/point-003 --archive ../archive --material Si --method QE --task cutoff1
python tools/research.py --root ../archive --data ../analysis --out ../study.html --open
~~~

`record` reads explicitly selected prepared directories. It verifies frozen inputs and manifests, then extracts diagnostics and a digest of the original output. QE and EPW use `run.log`, VASP uses `OUTCAR` and ShengBTE uses `BTE.KappaTensorVsT_CONV`. Attempts are grouped in argument order. A fresh task is created without copying raw logs, wavefunctions or potentials. Retain the originals, job IDs and version records. Investigate parse errors, missing exit codes and contradictory evidence independently.

1. Use **计算记录** (records) and **参数对比** to compare the planned settings, input and output echo. Follow evidence links back to the files. Consult the originals for fields missing from the comparison. [Earlier archives](records.md) remain readable.
2. `--data` reads supported tables and matching `*.dyn1.xml` files. Supply [plots.json](../tools/research_lab/README.md) in the same directory for QE bands, DOS/PDOS, matdyn paths and displacements. Verify energy reference, path breaks, frequency units and atom order. The `flvec` data already represent displacements. Avoid applying a second mass correction. Animation timing is illustrative.
3. On convergence and transport plots, keep model, channel and direction consistent. Examine each point's source and exclusions. Follow the [viewer guide](guide.md) to export figures. Preserve CSV, legend, units, energy zero and versions. Use `plot.csv` for custom curves. Generate a new offline page after data changes.

## 8. Troubleshooting and reproducibility

| Symptom | Next step |
| --- | --- |
| Existing directory, missing digest or checksum failure | Inspect binding, line endings, name case and source version. Choose a fresh directory. Preserve old manifests |
| Command missing or MPI failure | Check compute-node modules, executable, rank count, threads and libraries. Compare scheduler output with run.log |
| Scheduler finished but output is incomplete | Check scheduler state, script exit, engine end marker, numerical convergence and physical suitability separately. `inspect` returns 1 for a flagged report and 2 for a CLI or data error |
| Empty chart or excluded point | Check directory, standard name, T, normalization, direction, density units, open-circuit convention and provenance. Missing points remain missing |

Keep the project revision, interpreter and package versions, solver builds, input sources and hashes, resource settings, receipts, raw outputs and independent assessment. The offline exercise validates the local pipeline with synthetic data. Numerical results, target cluster behavior and publication readiness require separate validation. See [maintenance and private profiles](maintenance.md).
