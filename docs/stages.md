# Inputs, commands and checks for 27 stages

[Calculation tutorial](workflow.md) · [简体中文](stages.zh-CN.md)

Run from the repository root. The first two commands per stage create a synthetic card and fresh candidate with placeholder hashes. The last command needs actual output. For real work edit a separate card, bind files, use --assets as in the tutorial and select a verified profile. Replace MAXITER with the positive integer from CONTROL. Choose fresh names for repeated runs.

Dependencies refer to artifacts. Start at a static SCF if the cell is already validated. Compatible external cells, electronic states or force constants can satisfy dependencies. All checks are diagnostic.

Every card contains stage and assets. pw.x needs prefix, species, positions, cell and mesh/offset, using path for bands and origin for EPW coarse sampling. VASP uses tags. Other stages use groups. Dotted names below denote nested keys. Do not duplicate fixed values.

## 1. `relax` · Relax internal coordinates

**pw.x** · `relax.in` · Upstream validated structure and parameters

- Supply POSCAR / cell + UPF, mesh
- Required `system.ecutwfc, system.ecutrho, system.occupations, electrons.conv_thr, ions.ion_dynamics, control.forc_conv_thr`
- Fixed `control.calculation=relax, system.ibrav=0`
- Inspect final positions, forces
- Review · Check residual forces and constraints at fixed cell
- forc_conv_thr is in Ry/Bohr. Hitting nstep does not establish convergence.

```sh
python tools/flow.py example relax relax.json
python tools/flow.py prepare relax.json --name relax-trial
python tools/flow.py inspect relax runs/relax-trial/run.log
```

## 2. `vc-relax` · Relax the cell

**pw.x** · `vc-relax.in` · Upstream validated structure and parameters

- Supply cell + UPF, mesh
- Required `system.ecutwfc, system.ecutrho, system.occupations, electrons.conv_thr, ions.ion_dynamics, control.forc_conv_thr, cell.cell_dynamics`
- Fixed `control.calculation=vc-relax, system.ibrav=0`
- Inspect final cell, positions, stress
- Review · Check stress, cell degrees of freedom and a final static calculation
- press uses kbar. Check stress at a higher cutoff and verify the cell orientation.

```sh
python tools/flow.py example vc-relax vc-relax.json
python tools/flow.py prepare vc-relax.json --name vc-relax-trial
python tools/flow.py inspect vc-relax runs/vc-relax-trial/run.log
```

## 3. `scf` · Self-consistency

**pw.x** · `scf.in` · Upstream validated structure and parameters

- Supply approved cell + UPF, mesh
- Required `system.ecutwfc, system.ecutrho, system.occupations, electrons.conv_thr`
- Fixed `control.calculation=scf, system.ibrav=0`
- Inspect out/PREFIX.save, energy (Ry)
- Review · Converge cutoffs and k mesh, verify occupations and spin
- ecutwfc and ecutrho use Ry. conv_thr is extensive. For oscillation review occupations, magnetism and mixing.

```sh
python tools/flow.py example scf scf.json
python tools/flow.py prepare scf.json --name scf-trial
python tools/flow.py inspect scf runs/scf-trial/run.log
```

## 4. `bands` · Band path

**pw.x** · `bands.in` · Upstream scf

- Supply SCF charge + schema, path, nbnd
- Required `system.ecutwfc, system.ecutrho, system.occupations, electrons.conv_thr, system.nbnd`
- Fixed `control.calculation=bands, system.ibrav=0, electrons.startingpot=file`
- Inspect band eigenvalues in .save
- Review · Use the actual primitive basis and check band count and energy reference
- Each path row gives three fractional reciprocal coordinates and a segment count. A path gap covers only sampled points.

```sh
python tools/flow.py example bands bands.json
python tools/flow.py prepare bands.json --name bands-trial
python tools/flow.py inspect bands runs/bands-trial/run.log
```

## 5. `nscf` · Uniform NSCF

**pw.x** · `nscf.in` · Upstream scf

- Supply SCF charge + schema, mesh, nbnd
- Required `system.ecutwfc, system.ecutrho, system.occupations, electrons.conv_thr, system.nbnd`
- Fixed `control.calculation=nscf, system.ibrav=0, electrons.startingpot=file`
- Inspect eigenvalues, wavefunctions
- Review · Check the window, empty bands and integration mesh
- Choose nbnd for the target window. Rebuild SCF when the cell or potentials change.

```sh
python tools/flow.py example nscf nscf.json
python tools/flow.py prepare nscf.json --name nscf-trial
python tools/flow.py inspect nscf runs/nscf-trial/run.log
```

## 6. `epw-nscf` · Explicit EPW mesh

**pw.x** · `epw-nscf.in` · Upstream scf

- Supply SCF charge + schema, full mesh
- Required `system.ecutwfc, system.ecutrho, system.occupations, electrons.conv_thr, system.nbnd`
- Fixed `control.calculation=nscf, system.ibrav=0, electrons.startingpot=file, system.nosym=true, system.noinv=true`
- Inspect ordered k points, wavefunctions
- Review · Inspect full k order, disabled symmetry and k/q compatibility
- The template uses [0,1) and equal weights. Compare actual count and order, including any symmetry reduction.

```sh
python tools/flow.py example epw-nscf epw-nscf.json
python tools/flow.py prepare epw-nscf.json --name epw-nscf-trial
python tools/flow.py inspect epw-nscf runs/epw-nscf-trial/run.log
```

## 7. `ph` · DFPT phonons

**ph.x** · `ph.in` · Upstream scf

- Supply SCF save + wavefunctions, nq1–3
- Required `inputph.tr2_ph, inputph.fildyn, inputph.fildvscf, inputph.epsil, inputph.nq1, inputph.nq2, inputph.nq3`
- Fixed `inputph.ldisp=true`
- Inspect dyn*, dvscf, phsave
- Review · Check every q and irrep, choose dielectric treatment for the material
- tr2_ph sets the perturbation threshold. For missing indices inspect q batches and prefixes.

```sh
python tools/flow.py example ph ph.json
python tools/flow.py prepare ph.json --name ph-trial
python tools/flow.py inspect ph runs/ph-trial/run.log
```

## 8. `bands-pp` · Band post-processing

**bands.x** · `bands-pp.in` · Upstream bands

- Supply bands .save, filband
- Required `bands.filband`
- Fixed `—`
- Inspect filband.gnu
- Review · Check order at crossings, supply a verified energy zero
- Preserve k order. Insert breaks between disconnected segments before interpreting crossings.

```sh
python tools/flow.py example bands-pp bands-pp.json
python tools/flow.py prepare bands-pp.json --name bands-pp-trial
python tools/flow.py inspect bands-pp runs/bands-pp-trial/run.log
```

## 9. `dos` · Total DOS

**dos.x** · `dos.in` · Upstream nscf

- Supply NSCF .save, fildos, deltae
- Required `dos.fildos, dos.deltae`
- Fixed `—`
- Inspect DOS vs eV
- Review · Check integration, broadening, Fermi level and spin columns
- deltae uses eV. Specify the energy origin and label the first header column in eV.

```sh
python tools/flow.py example dos dos.json
python tools/flow.py prepare dos.json --name dos-trial
python tools/flow.py inspect dos runs/dos-trial/run.log
```

## 10. `projwfc` · Projected DOS

**projwfc.x** · `projwfc.in` · Upstream nscf

- Supply NSCF .save + wavefunctions
- Required `projwfc.filpdos, projwfc.deltae`
- Fixed `—`
- Inspect pdos_tot, pdos_atm*
- Review · Check projection completeness and grids, avoid double counting
- deltae uses eV. Check spin, atom and orbital indices. Avoid summing LDOS and its components together.

```sh
python tools/flow.py example projwfc projwfc.json
python tools/flow.py prepare projwfc.json --name projwfc-trial
python tools/flow.py inspect projwfc runs/projwfc-trial/run.log
```

## 11. `q2r` · Real-space IFCs

**q2r.x** · `q2r.in` · Upstream ph

- Supply complete dyn set + index
- Required `input.fildyn, input.flfrc, input.zasr`
- Fixed `—`
- Inspect flfrc
- Review · Keep a consistent q mesh and charge sum rule
- Match fildyn to ph. For missing equivalents check the original q grid and version.

```sh
python tools/flow.py example q2r q2r.json
python tools/flow.py prepare q2r.json --name q2r-trial
python tools/flow.py inspect q2r runs/q2r-trial/run.log
```

## 12. `matdyn` · Dispersion and modes

**matdyn.x** · `matdyn.in` · Upstream q2r

- Supply flfrc, q path, optional flvec
- Required `input.flfrc, input.asr, input.flfrq`
- Fixed `input.q_in_band_form=true, input.q_in_cryst_coord=true`
- Inspect flfrq, flvec
- Review · Inspect imaginary modes, acoustic sum rule, polar limit and mode normalization
- flvec and fleig use different normalization. Check coordinate and frequency units before importing.

```sh
python tools/flow.py example matdyn matdyn.json
python tools/flow.py prepare matdyn.json --name matdyn-trial
python tools/flow.py inspect matdyn runs/matdyn-trial/run.log
```

## 13. `epw-coarse` · Coarse electron–phonon coupling

**epw.x** · `epw-coarse.in` · Upstream epw-nscf, ph

- Supply NSCF .save, assembled dvscf/dyn + phsave
- Required `inputepw.nbndsub, inputepw.dvscf_dir, inputepw.nk1, inputepw.nk2, inputepw.nk3, inputepw.nq1, inputepw.nq2, inputepw.nq3, inputepw.proj(1), inputepw.dis_win_max, inputepw.dis_froz_max`
- Fixed `inputepw.elph=true, inputepw.epwread=false, inputepw.epwwrite=true, inputepw.wannierize=true, inputepw.scattering=false`
- Inspect epmatwp1, ukk, interpolation data
- Review · Stage perturbations for this release and compare Wannier bands and phonons
- Windows use eV. For poor interpolation revisit projections, skipped bands, frozen window and reference.

```sh
python tools/flow.py example epw-coarse epw-coarse.json
python tools/flow.py prepare epw-coarse.json --name epw-coarse-trial
python tools/flow.py inspect epw-coarse runs/epw-coarse-trial/run.log
```

## 14. `epw-serta` · SERTA transport

**epw.x** · `epw-serta.in` · Upstream epw-coarse

- Supply coarse archive, fine grids, carrier, temps
- Required `inputepw.nbndsub, inputepw.dvscf_dir, inputepw.nk1, inputepw.nk2, inputepw.nk3, inputepw.nq1, inputepw.nq2, inputepw.nq3, inputepw.nkf1, inputepw.nkf2, inputepw.nkf3, inputepw.nqf1, inputepw.nqf2, inputepw.nqf3, inputepw.ncarrier, inputepw.nstemp, inputepw.temps, inputepw.fsthick, inputepw.degaussw`
- Fixed `inputepw.elph=true, inputepw.epwread=true, inputepw.epwwrite=false, inputepw.wannierize=false, inputepw.scattering=true, inputepw.carrier=true, inputepw.int_mob=false, inputepw.scattering_serta=true, inputepw.iterative_bte=false, inputepw.restart=false, inputepw.selecqread=false`
- Inspect mobility tensor by T
- Review · Check carrier sign, density, broadening and fine meshes
- Check the installed release’s signed ncarrier convention in cm⁻³. Vary fsthick, degaussw and fine meshes.

```sh
python tools/flow.py example epw-serta epw-serta.json
python tools/flow.py prepare epw-serta.json --name epw-serta-trial
python tools/flow.py inspect epw-serta runs/epw-serta-trial/run.log
```

## 15. `epw-ibte` · Iterative BTE

**epw.x** · `epw-ibte.in` · Upstream epw-coarse

- Supply coarse archive, fine grids, mob_maxiter
- Required `inputepw.nbndsub, inputepw.dvscf_dir, inputepw.nk1, inputepw.nk2, inputepw.nk3, inputepw.nq1, inputepw.nq2, inputepw.nq3, inputepw.nkf1, inputepw.nkf2, inputepw.nkf3, inputepw.nqf1, inputepw.nqf2, inputepw.nqf3, inputepw.ncarrier, inputepw.nstemp, inputepw.temps, inputepw.fsthick, inputepw.degaussw, inputepw.mob_maxiter`
- Fixed `inputepw.elph=true, inputepw.epwread=true, inputepw.epwwrite=false, inputepw.wannierize=false, inputepw.scattering=true, inputepw.carrier=true, inputepw.int_mob=false, inputepw.scattering_serta=true, inputepw.iterative_bte=true, inputepw.restart=false, inputepw.selecqread=false`
- Inspect IBTE tensor, convergence messages
- Review · Check last iteration for each temperature and channel, review iteration caps
- Match temps to nstemp. Use the final block of this run and carrier only. Ignore stale declarations.

```sh
python tools/flow.py example epw-ibte epw-ibte.json
python tools/flow.py prepare epw-ibte.json --name epw-ibte-trial
python tools/flow.py inspect epw-ibte runs/epw-ibte-trial/run.log
```

## 16. `vasp-relax` · VASP relaxation

**vasp_std** · `INCAR` · Upstream validated structure and parameters

- Supply POSCAR, KPOINTS, POTCAR, INCAR
- Required `ENCUT, EDIFF, ISMEAR, ISTART, IBRION, ISIF, NSW, EDIFFG`
- Fixed `—`
- Inspect CONTCAR, OUTCAR
- Review · Check ionic and electronic convergence and cell constraints
- ENCUT and EDIFF use eV. Negative EDIFFG sets a force tolerance in eV/Å. Positive uses energy.

```sh
python tools/flow.py example vasp-relax vasp-relax.json
python tools/flow.py prepare vasp-relax.json --name vasp-relax-trial
python tools/flow.py inspect vasp-relax runs/vasp-relax-trial/OUTCAR
```

## 17. `vasp-scf` · VASP static SCF

**vasp_std** · `INCAR` · Upstream validated structure and parameters

- Supply approved POSCAR, potentials, mesh
- Required `ENCUT, EDIFF, ISMEAR, ISTART`
- Fixed `ICHARG=2, LCHARG=true, NSW=0`
- Inspect CHGCAR, OUTCAR
- Review · Converge ENCUT and k mesh, inspect entropy and magnetism
- Static NSW=0. Verify ENCUT and magnetic moments. Compare like energies, keeping TOTEN distinct from extrapolated energy.

```sh
python tools/flow.py example vasp-scf vasp-scf.json
python tools/flow.py prepare vasp-scf.json --name vasp-scf-trial
python tools/flow.py inspect vasp-scf runs/vasp-scf-trial/OUTCAR
```

## 18. `vasp-bands` · VASP bands

**vasp_std** · `INCAR` · Upstream vasp-scf

- Supply same structure + CHGCAR, line KPOINTS
- Required `ENCUT, EDIFF, ISMEAR, ISTART`
- Fixed `ICHARG=11, NSW=0, ISYM=0`
- Inspect EIGENVAL, PROCAR if enabled
- Review · Verify path and primitive basis, use the matching SCF reference
- ICHARG=11 fixes charge. For localized-orbital corrections inspect LMAXMIX and restart consistency.

```sh
python tools/flow.py example vasp-bands vasp-bands.json
python tools/flow.py prepare vasp-bands.json --name vasp-bands-trial
python tools/flow.py inspect vasp-bands runs/vasp-bands-trial/OUTCAR
```

## 19. `vasp-dos` · VASP DOS

**vasp_std** · `INCAR` · Upstream vasp-scf

- Supply CHGCAR, dense mesh, LORBIT, NEDOS
- Required `ENCUT, EDIFF, ISMEAR, ISTART, LORBIT, NEDOS`
- Fixed `ICHARG=11, NSW=0`
- Inspect DOSCAR
- Review · Check energy range, projections and spin channels
- NEDOS counts grid points. Use static output and distinguish per-cell from volume-normalized DOS.

```sh
python tools/flow.py example vasp-dos vasp-dos.json
python tools/flow.py prepare vasp-dos.json --name vasp-dos-trial
python tools/flow.py inspect vasp-dos runs/vasp-dos-trial/OUTCAR
```

## 20. `vasp-boltztrap` · BoltzTraP sampling

**vasp_std** · `INCAR` · Upstream vasp-scf

- Supply CHGCAR, dense uniform k mesh
- Required `ENCUT, EDIFF, ISMEAR, ISTART`
- Fixed `ICHARG=11, NSW=0`
- Inspect EIGENVAL → external BoltzTraP .trace
- Review · Check converter, units, volume, carrier convention and relaxation time
- Check conduction-band coverage. This stage runs VASP only. Use a compatible external BoltzTraP conversion.

```sh
python tools/flow.py example vasp-boltztrap vasp-boltztrap.json
python tools/flow.py prepare vasp-boltztrap.json --name vasp-boltztrap-trial
python tools/flow.py inspect vasp-boltztrap runs/vasp-boltztrap-trial/OUTCAR
```

## 21. `vasp-mass` · Band curvature

**vasp_std** · `INCAR` · Upstream vasp-scf

- Supply CHGCAR, local k path, LORBIT
- Required `ENCUT, EDIFF, ISMEAR, ISTART, LORBIT`
- Fixed `ICHARG=11, NSW=0`
- Inspect EIGENVAL / PROCAR
- Review · Choose valley, band, direction and fitting window explicitly
- Include the center and both sides with at least five samples. Check band switches, degeneracy and 2π.

```sh
python tools/flow.py example vasp-mass vasp-mass.json
python tools/flow.py prepare vasp-mass.json --name vasp-mass-trial
python tools/flow.py inspect vasp-mass runs/vasp-mass-trial/OUTCAR
```

## 22. `vasp-strain` · Deformation potential

**vasp_std** · `INCAR` · Upstream vasp-scf

- Supply paired strained cells, identical settings
- Required `ENCUT, EDIFF, ISMEAR, ISTART`
- Fixed `ICHARG=2, NSW=0`
- Inspect strain, aligned edge energies
- Review · Track the same valley, align potentials and specify strain convention
- Strain is a fraction. Use consistent internal relaxation and potential alignment for the same valley.

```sh
python tools/flow.py example vasp-strain vasp-strain.json
python tools/flow.py prepare vasp-strain.json --name vasp-strain-trial
python tools/flow.py inspect vasp-strain runs/vasp-strain-trial/OUTCAR
```

## 23. `vasp-elastic` · Elastic tensor

**vasp_std** · `INCAR` · Upstream vasp-scf

- Supply relaxed cell, ISIF, NFREE
- Required `ENCUT, EDIFF, ISMEAR, ISTART, ISIF, NFREE, NSW`
- Fixed `IBRION=6`
- Inspect OUTCAR elastic moduli
- Review · Separate relaxed and clamped tensors, check stress units
- Divide kbar by 10 for GPa. Reorder both axes for the target Voigt convention.

```sh
python tools/flow.py example vasp-elastic vasp-elastic.json
python tools/flow.py prepare vasp-elastic.json --name vasp-elastic-trial
python tools/flow.py inspect vasp-elastic runs/vasp-elastic-trial/OUTCAR
```

## 24. `vasp-born` · Born charges

**vasp_std** · `INCAR` · Upstream vasp-scf

- Supply insulating cell, response settings
- Required `ENCUT, EDIFF, ISMEAR, ISTART, NSW`
- Fixed `IBRION=8, LEPSILON=true`
- Inspect dielectric tensor, Born charges
- Review · Check insulating state, atom order and tensor orientation
- Verify tensor layout and the charge sum rule. Choose an appropriate treatment for metals.

```sh
python tools/flow.py example vasp-born vasp-born.json
python tools/flow.py prepare vasp-born.json --name vasp-born-trial
python tools/flow.py inspect vasp-born runs/vasp-born-trial/OUTCAR
```

## 25. `vasp-ifc2` · Harmonic forces

**vasp_std** · `INCAR` · Upstream vasp-scf

- Supply Phonopy displacements, supercell mesh
- Required `ENCUT, EDIFF, ISMEAR, ISTART, PREC, ISYM`
- Fixed `IBRION=-1, NSW=0, ICHARG=2`
- Inspect forces → FORCE_CONSTANTS_2ND
- Review · One run per displacement. Inspect residual forces, cell size and stability
- Do not relax displacements. Check order, force units and supercell mapping. Keep each output.

```sh
python tools/flow.py example vasp-ifc2 vasp-ifc2.json
python tools/flow.py prepare vasp-ifc2.json --name vasp-ifc2-trial
python tools/flow.py inspect vasp-ifc2 runs/vasp-ifc2-trial/OUTCAR
```

## 26. `vasp-ifc3` · Anharmonic forces

**vasp_std** · `INCAR` · Upstream vasp-scf

- Supply thirdorder displacements, cutoff
- Required `ENCUT, EDIFF, ISMEAR, ISTART, PREC, ISYM`
- Fixed `IBRION=-1, NSW=0, ICHARG=2`
- Inspect forces → FORCE_CONSTANTS_3RD
- Review · Match harmonic settings and verify cutoff and displacement order
- Reconcile every displacement. The third-order header is a block count, not a supercell size.

```sh
python tools/flow.py example vasp-ifc3 vasp-ifc3.json
python tools/flow.py prepare vasp-ifc3.json --name vasp-ifc3-trial
python tools/flow.py inspect vasp-ifc3 runs/vasp-ifc3-trial/OUTCAR
```

## 27. `shengbte` · Lattice thermal conductivity

**ShengBTE** · `CONTROL` · Upstream vasp-ifc2, vasp-ifc3

- Supply both IFCs, CONTROL, optional Born tensors
- Required `allocations.nelements, allocations.natoms, allocations.ngrid(:), crystal.lfactor, crystal.scell(:), crystal.elements, crystal.types, parameters.scalebroad, flags.nonanalytic, flags.convergence`
- Fixed `—`
- Inspect BTE.KappaTensorVsT_CONV
- Review · Verify length scale, supercell, T, iterations, cutoff, broadening and grid
- Use lfactor=0.1 for lattice vectors in Å. Hold rows reaching maxiter. sg carries an additional inverse length unit.

```sh
python tools/flow.py example shengbte shengbte.json
python tools/flow.py prepare shengbte.json --name shengbte-trial
python tools/flow.py inspect shengbte runs/shengbte-trial/BTE.KappaTensorVsT_CONV --maxiter MAXITER
```
