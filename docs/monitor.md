# Running and watching jobs

[简体中文](monitor.zh-CN.md) · [Workflow](workflow.md) · [Profiles](../config)

## Choose where the commands run

Run the Python tools on your workstation. A profile with an empty `ssh_host` reads the local scheduler, or local run metadata when the scheduler is local. To read a remote scheduler, put **only an SSH config alias** in your private profile. Use the SSH client, key agent and host verification already approved by your site. Confirm the host key separately. Never paste a password, private key, login address or token into a profile or page.

Start with [local](../config/local.example.json), [Torque PBS](../config/pbs.example.json) or [Slurm](../config/slurm.example.json). Copy only the relevant example. Keep private profiles outside Git. On Linux use `cp config/slurm.example.json ../station.local.json`. From PowerShell use `Copy-Item config/slurm.example.json ../station.local.json`. The JSON below is an example for monitoring a PBS site via a **fictitious** SSH alias. Change IDs and paths or leave jobs empty to discover your queue.

~~~json
{
  "scheduler": "pbs",
  "pbs_style": "select",
  "pbs_discovery": "qselect",
  "ssh_host": "research-alias",
  "history": true,
  "refresh_seconds": 60,
  "timeout": 15,
  "tail_lines": 30,
  "jobs": [
    {"id": "1234", "stage": "scf", "log": "/scratch/example/scf/run.log"},
    {"id": "1235", "stage": "vasp-relax", "log": "/scratch/example/relax/OUTCAR"}
  ]
}
~~~

Only use a trusted profile. The service reads the profile once. Restart it to change hosts or paths. Working directories and log locations can identify a researcher. Share neither raw snapshots nor the private local URL. For remote access, observe local approval, VPN, queue and refresh policies. If a connection is lost, turn off polling, stop the service, and verify access separately.

## Get a view without running a calculation

~~~sh
python tools/flow.py doctor --config ../station.local.json
python tools/flow.py serve --config ../station.local.json --open
~~~

The first command checks JSON and local executable resolution without invoking a solver or SSH. The second prints a random loopback URL ending in `#jobs`. Use that URL in your own browser if launching fails. The first query runs when **作业查询** opens. Choose **立即刷新** to refresh, or select a polling interval in **自动刷新**. Choose **关闭** for manual mode. The timer stops when leaving the page. Ctrl+C stops the service. Use a single browser tab. The server accepts only a fixed read operation at its random path, validates the Host and Origin headers, serves no filesystem tree, and listens only on 127.0.0.1.

Filter by state, ID, name, stage or directory. Click a job ID to see the exit code, resources, last activity, reported errors and log excerpt. A failed refresh keeps the previous timestamp and shows a warning. A local scheduler query is still a real read. The static demo and ordinary offline snapshots do not poll.

If a browser cannot contact a loopback service, save a fresh snapshot on the machine that can read the queue, transfer the file privately, and import it in **作业查询 → 导入作业快照**.

~~~sh
python tools/flow.py snapshot --config ../station.local.json ../first.jobs.json
python tools/research.py --standalone --jobs ../first.jobs.json --open
~~~

Choose a new file for each capture. Reloading HTML only reloads embedded data. **历史作业** displays archived records. To test without a scheduler, run [the synthetic replay](../examples/mini/README.md) and open **作业查询**. For a completed local script use `{"scheduler":"local","jobs":[{"id":"case1","workdir":"runs/case1","stage":"scf"}]}`. A local workdir is relative to the profile. An explicit local log is also relative to the profile. Remote logs must be absolute POSIX paths. Only registered logs are tailed, never paths inferred from remote output.

## Settings and units

| Key | Meaning |
| --- | --- |
| scheduler, run_root | local, pbs or slurm. Run tree relative to profile. CLI --root is relative to the caller. Use a private fresh run name. |
| ranks, nodes, threads | Total MPI processes, node count and OpenMP threads per rank. Use equal ranks per node. Local accepts one node. |
| queue, walltime, memory_mb | Optional queue/partition, positive HH:MM:SS, memory per node in scheduler MB. Zero omits the memory request. Torque requests the aggregate. Slurm and PBS select request per node. Verify site policies and units. |
| launcher | List of literal arguments, e.g. ["mpirun","-np","{ranks}"]. Multiple ranks require that placeholder. Site-specific affinity and pools are separate decisions. |
| executables, environment | Map canonical executable names to a single executable path on the compute host. Environment values are literal strings written to run.sh. Use a trusted wrapper for module loading, do not put shell commands or credentials here. |
| pbs_style, pbs_discovery | torque uses nodes/ppn. select uses select/ncpus/mpiprocs. Query with qselect or set qstat for Torque-style user tables. |
| commands | Optional absolute paths to qselect, qstat, squeue and sacct, preserving the program name. Use real scheduler tools, not compatibility shims. |
| ssh_host, history | SSH alias for queries only. Empty means same machine. History is optional. It needs accounting access and site retention. |
| jobs | At most 100 pinned records with id and optional name, stage, workdir and log. Use full IDs for arrays. Other owned jobs may also appear. |
| refresh_seconds, timeout, tail_lines | 0 or 15–86400 seconds between queries, 1–120 seconds per command, last 1–200 lines of up to 64 KiB per log. Limit remote logs to a few important jobs. |

CLI overrides for prepare and sweep include --scheduler, --root, --ranks, --threads, --queue, --memory-mb and --walltime. Changing scheduler does not translate MPI arguments. Start from its own profile.

## What counts as evidence

- **PBS** discovers the current account with id, uses qselect -u or qstat -u and then qstat -f, and discards rows without a matching owner. The first 300 active IDs are inspected. Finished C/F requires an exit code for completed or failed. A deletion message can indicate cancellation. E is exiting. PBS select with history can query qstat -xf for specified absent jobs if enabled by the site. Torque may purge jobs. Missing evidence stays unknown. See [Torque qstat](https://docs.adaptivecomputing.com/torque/6-1-1/adminGuide/Content/topics/torque/commands/qstat.htm).
- **Slurm** uses [squeue](https://slurm.schedmd.com/squeue.html) for live jobs. Optional [sacct](https://slurm.schedmd.com/sacct.html) uses selected IDs or the default accounting window. Allocation rows supply state and exit code. A batch step can supply MaxRSS. Live rows take priority. Missing accounting, cancelled, failed, queued, running and unknown have distinct meanings. Allocation CPU count is not actual CPU utilization.
- **Local** reads run.json, run.started and run.status. On Linux a matching process ID and start tick can indicate running. Without proof of liveness or exit, status stays unknown. An exit code of zero only describes the script.
- **Solver** evidence is separate. A line such as “Completed 2 of 5 steps” supplies a count. An iteration index or walltime alone never supplies a percentage. EPW requires its own timing footer. An IBTE message may refer to a single channel. A log tail can miss earlier failures. Use full-file inspect, then the stage-specific convergence and model checks. No report here grants scientific approval.

SSH uses noninteractive mode, strict host-key verification and no forwarding. A failed query cannot submit anything. Review private logs before export, even with basic secret-line filtering. The browser has no submit, cancel, arbitrary-command or arbitrary-path endpoint.
