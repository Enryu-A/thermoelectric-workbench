# Maintaining public and private installations

[简体中文](maintenance.zh-CN.md) · [Tutorial](workflow.md) · [Security](../SECURITY.md) · [Provenance](../THIRD_PARTY_NOTICES.md)

## One shared implementation

Keep the public checkout, private site adapter, job directories and research archive separate. The shared checkout owns the 27-stage catalog, input validation, converters, plotting, synthetic fixtures and read-only query adapters. The private side owns the location of that checkout, resource policy, approved binaries, environment setup, transfer procedures, credentials, ledgers, scientific evidence and acceptance rules. The public tool never needs to discover or import your private project.

For a standalone installation, copy a sample profile to a private directory. Call `python /path/to/checkout/tools/flow.py prepare ... --config /path/to/station.local.json` with explicit input and output paths. A site wrapper can select a trusted checkout through a local setting and invoke the same CLI. Keep local approval and submission procedures unchanged. Do not add site logic to the common physics code.

| Contract | Integration rule |
| --- | --- |
| `flow.py catalog` → `teflow/catalog-1` | Compare stage IDs, engine, input name, required fields and fixed values before exposing the stage browser |
| `jobkit.py` and `flow.py prepare` | They share the input renderer. A private wrapper may add scheduling metadata separately. Compare the actual scientific input byte for byte before adopting it |
| `teflow/run-1`, `params.json` and the SHA-256 lists | Freeze each attempt independently. Keep original outputs and versions even after `record` |
| `teflow/jobs-1` | Import a private snapshot in the jobs view or start the loopback service. Preserve unknown state and distinguish technical exit from convergence |

Use `TE_WORKBENCH_HOME` if the **private wrapper** supports it. The public CLI does not need this variable. A private installation may keep legacy commands available when an external checkout is missing. For example, a wrapper may fall back to the earlier offline viewer if catalog checks fail. Never load scripts from a checkout you do not trust.

## Taking a public fix into a private installation

1. Inspect upstream commits, open issues and proposed changes. Pick a reviewed version in a separate checkout. Keep your current working version and local profiles intact.
2. Run the checks below in the new checkout and compare the printed catalog with your private contract. Rehearse one synthetic card and a local snapshot. If a renderer, default, unit or dependency changed, check the specific affected inputs and analyses.
3. Change only the private pointer to the verified checkout. Record its revision and local changes in your private ledger. Roll back by restoring the old pointer. Do not regenerate old outputs in place.

~~~sh
python tools/flow.py plan epw-ibte
python tools/flow.py doctor --config config/local.example.json
python tools/replay.py ../upgrade-check
python -B -X utf8 -m unittest discover -s tests -p "test_flow*.py"
node --test tests/test_research_web.cjs
~~~

## Moving a private improvement upstream

Start from the public baseline. Recreate the smallest reusable change and a synthetic failing case on a public development branch. Keep personal paths, machine details, files, service credentials, site policies and private history out of the patch. Replace environment assumptions with explicit profile fields. Preserve authorship, license and the public source when adapting third-party code. If provenance is unclear, keep the original private and implement an interoperable reader from the file specification.

Review the exact tracked diff and untracked file list. Ignore rules are only a backstop. Check generated HTML, screenshots, examples and archives independently. Run tests for the affected units and paths. Rebuild the public demonstration with `python -B -I -S -X utf8 tools/build_demo.py ../demo-candidate.html` from the fixed synthetic fixture only. Review it before replacing the tracked page. Never publish a file produced by `research.py`, `replay.py` or `snapshot`.

For stage changes edit [stage definitions](../.dsh/skills/thermoelectric/templates/stages.json) and [workflow notes](../tools/teflow/stages.json) together. Run `python tools/stage_guide.py ../stages.md` and `python tools/stage_guide.py ../stages.zh-CN.md --zh` to new paths. Compare with both checked-in guides before updating them. [Tests](../tests/README.md) check agreement.

## Scientific changes and historical impact

[PR #1](https://github.com/dkren821/thermoelectric-workbench/pull/1) addresses decimal density identity and DOS energy units. Recheck past mixed m⁻³ and cm⁻³ comparisons, duplicate detection and plots where the energy axis was ambiguous. Keep old exports. Regenerate on authorized copies only. For lattice transport, keep CONV, RTA and small-grain coefficients separate and check exact temperatures and iteration caps. Mode sums must match the independently reported RTA diagonal at each T. A successful replay does not validate these conditions for a material.
