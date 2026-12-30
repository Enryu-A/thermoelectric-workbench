# From QE to EPW: stage inputs and diagnose incomplete runs

[简体中文](epw.zh-CN.md) · [Start with Si](real.md#si) · [Stage reference](stages.md) · [Monitoring](monitor.md)

`epw-assets` assembles completed SCF, PH and full-grid EPW NSCF products in a **new private directory**. The source files stay in place. No EPW process starts. Use the command with this project's `teflow/run-1` directories. In a Windows test, the dedicated NSCF calculation and file transfer completed. EPW 6.0 later terminated early. No usable electron–phonon matrix, mobility or thermoelectric result was obtained.

## 1. Distinguish the two NSCF calculations

Continue from the [Si example](real.md#si) with `../onecore.json`, the 55 Ry SCF and `phonons`. Keep this separate from the symmetry-reduced 6×6×6 DOS sampling. The first line prepares inputs. The second line consumes local CPU time. Skip to the next section if you already have these results.

~~~sh
python examples/real/si_epw.py --config ../onecore.json
bash ../si-runs/epw-nscf/run.sh
python tools/flow.py inspect epw-nscf ../si-runs/epw-nscf/run.log
~~~

Check `epw-nscf.in` and `run.log`. This example uses a 4×4×4 grid of 64 explicit, equally weighted k points in [0,1), with `nosym` and `noinv` enabled, and 12 bands. Each k dimension is divisible by the corresponding q dimension. Check `epw-request.json` against the actual eigenvalues at every k point. In our test the two Si atoms provided four sp³ projections each, giving a subspace of size eight. The largest eighth-band energy was 16.3472 eV and the lowest ninth-band energy was 12.6873 eV on the original energy scale. An outer maximum of 17 eV and frozen interval of −6 to 8 eV satisfied the state-count requirements on this grid. Check interpolation before using these parameters. Choose windows independently for other systems.

## 2. Stage the required files

~~~sh
python tools/flow.py epw-assets ../si-runs/cutoff/point-003 ../si-runs/phonons ../si-runs/epw-nscf ../si-runs/epw-request.json ../epw-handoff
~~~

The five arguments are the SCF, PH and dedicated EPW NSCF directories, a reviewed coarse-grid request and the new destination. For other materials, start with `python tools/flow.py card epw-coarse ../request.json`. Supply the real `prefix`, `nbndsub`, projections, windows, coarse grids and algorithm choices. Keep `assets` as the empty object `{}` and set `dvscf_dir` to `./save/`. Preserve the original cards and raw outputs.

- The supported layout is a regular unshifted 3D grid, a scalar nonmagnetic system with UPF v2 NC or US potentials, QE 7.x XML dynamical matrices, one `out/_ph0`, a single perturbation file per q point and one `wfcN.dat` per k point. Names follow [QE 7.5 pp.py](https://github.com/QEF/q-e/blob/qe-7.5/EPW/bin/pp.py). Handle PAW, magnetism, SOC, HDF5, partitioned files, other layouts and long-range corrections separately.
- Check the inputs, exit codes, prefix, lattice and species, charge and schema digests, UPFs, k+q closure and PH index. Compare the q coordinates across the index, `control_ph.xml` and dynamical matrices, and check the IDs in `patterns.N.xml`. The PH wavefunction list and hashes must match the original SCF files and PH copies. The adapter uses `GEOMETRY_INFO/AT` from the matrix XML to convert q to fractional reciprocal coordinates. It rejects off-grid points and repeated grid indices modulo reciprocal translations. It does not recompute the crystal point group or prove completeness of the irreducible set. Files go to `assets/out/PREFIX.save`, `assets/save/PREFIX.phsave`, `assets/save/PREFIX.dyn_qN.xml` and `assets/save/PREFIX.dvscf_qN`. The grid index is copied to `assets/PREFIX.dyn0.xml`. Existing destinations are preserved.
- On exit 0 review warnings in `review.json` and check `bound.json`. Exit 1 keeps the original log conflicts, `needs-review.json` and staged copies for diagnosis. Exit 2 indicates an input or operation error. Inspect the terminal message and use a fresh destination after an interruption. This command never runs a solver or modifies a job.

The local test staged 92 files. The SCF potential used LF. The Windows `.save` copy used CRLF. The two raw SHA-256 values differ and the bytes agree after CRLF normalization. We matched the SCF and NSCF log checksums to the corresponding files and retained the original MD5 warnings and exit code 1. Check `potential_checks`, original files and upstream records. Never bypass review by changing hashes, renaming a pending card or suppressing warnings.

## 3. Distinguish termination from physical validity

Prepare the run directory only after resolving source differences and passing the preflight with a compatible solver. The first line below prepares a directory. Run the solver according to local policy before using the second line for diagnostics.

~~~sh
python tools/flow.py prepare ../epw-handoff/bound.json --assets ../epw-handoff/assets --config ../onecore.json --name epw-coarse
python tools/flow.py inspect epw-coarse ../si-runs/epw-coarse/run.log
~~~

Check `epw.x` under `executables` in the profile first. With the [Windows QE 7.5 build](https://github.com/QMatSuite/quantum-espresso-windows-exe/releases/tag/qe-7.5-win-oneapi-msmpi), Wannier90 reported completion. EPW stopped after printing crystal symmetries. Bash recorded exit 127 and an isolated native diagnostic returned `0xC0000374`. The monitor reported failure and the parser found no end marker. Upstream [issue 847](https://gitlab.com/QEF/q-e/-/work_items/847) concerns a similar step in a different build. A common cause is unconfirmed. Keep the required symmetry settings and discard the incomplete matrices from consideration. When changing builds, check binary compatibility for every upstream product.

After a successful coarse-grid run, use `post check_wannier_windows`, `post compare_wannier` and `post compare_qe_phonons` to check the windows, bands and phonon interpolation. Follow the [EPW input reference](https://docs.epw-code.org/Inputs/Inputs.html) and [general workflow](workflow.md) to review carrier sign, polar terms, temperature, broadening, fine grids and SERTA / IBTE convergence. Neither a shell exit nor a partial `ukk` file establishes mobility.
