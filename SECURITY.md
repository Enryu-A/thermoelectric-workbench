# Security and research privacy

Keep snapshots, raw calculation outputs, job receipts and credentials in private storage. A generated HTML file can embed research data, file paths and identifiers. An exported figure may also carry provenance. Inspect files before sharing.

- Run the workbench only on directories you are authorized to read. Open only trusted snapshots. Keep source files separate from generated outputs.
- Use the fixed [synthetic demo builder](tools/build_demo.py) for the public example. Never deploy a local research snapshot.
- Use an isolated working directory for post-processing. Review third-party code before running it. Treat metadata and scientific outputs as untrusted inputs.

## Job monitor and site settings

The [read-only monitor](docs/monitor.md) is opt-in. Only use authorized accounts and trusted SSH profiles. Keep strict host key checks enabled. Do not publish the loopback URL, proxy the service or expose it to a network. Stop the service when finished. The server never accepts user-supplied shell commands or arbitrary log paths from the browser. Log filtering is best-effort. Review even apparently clean snapshots before sharing.

Keep station profiles, private SSH configuration, manifests, generated scripts, job JSON, local archives, raw outputs and licensed potentials outside this checkout. Execution settings are trusted code inputs. Use only reviewed launchers and executables. Hashes detect accidental changes relative to a trusted manifest and cannot authenticate a replacement bundle.

站点配置、日志、作业号、运行脚本和科研快照均应私存。使用[独立查询](docs/monitor.zh-CN.md)前先核对授权、SSH 别名及主机指纹。禁止对外转发服务地址。

If the repository offers private vulnerability reporting, use it for sensitive findings. Otherwise open an issue asking for a private contact channel without posting details, exploit material, secrets or personal data. For an accidental exposure, revoke affected credentials with the issuing service promptly.

发现敏感问题时，请勿在公开 issue 中上传私人文件、真实计算记录或访问凭据。复现材料优先使用最小合成输入。
