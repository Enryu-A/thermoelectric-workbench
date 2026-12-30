# Security and research privacy

Keep snapshots, raw calculation outputs, job receipts and credentials in private storage. A generated HTML file can embed research data, file paths and identifiers. An exported figure may also carry provenance. Inspect files before sharing.

- Run the workbench only on directories you are authorized to read. Open only trusted snapshots. Keep source files separate from generated outputs.
- Use the fixed [synthetic demo builder](tools/build_demo.py) for the public example. Never deploy a local research snapshot.
- Use an isolated working directory for post-processing. Review third-party code before running it. Treat metadata and scientific outputs as untrusted inputs.

If the repository offers private vulnerability reporting, use it for sensitive findings. Otherwise open an issue asking for a private contact channel without posting details, exploit material, secrets or personal data. For an accidental exposure, revoke affected credentials with the issuing service promptly.

发现敏感问题时，请勿在公开 issue 中上传私人文件、真实计算记录或访问凭据。复现材料优先使用最小合成输入。
