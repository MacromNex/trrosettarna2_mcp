# Step 6: MCP Server and Tools

Built 2026-11-29, after the original pipeline run left `src/`, `scripts/`
and `configs/` empty (see "Pipeline gap" below).

## Server

`src/server.py` — FastMCP server named `trRosettaRNA2`, 16 tools.
`src/jobs/manager.py` — background job manager with durable per-job
metadata, logs and results under `jobs/<job_id>/`.

## Scripts

The six use cases collapse into three CLI scripts, because UC-001, UC-002,
UC-005 and UC-006 are the same `trRNA2.predict` entry point under different
flags:

| Script | Covers | Key options |
|--------|--------|-------------|
| `scripts/predict_structure.py` | UC-001, UC-002, UC-005, UC-006 | `--input --output [--ss --ss-format] [--pyrosetta --fasta --nmodels --dcut]` |
| `scripts/predict_secondary_structure.py` | UC-003 | `--input --output --nrows --threshold --gpu` |
| `scripts/generate_msa.py` | UC-004 | `--input --output --database --cpu` |

`scripts/lib/path_utils.py` provides path containment (install directory by
default, widened with `TRRNA2_ALLOWED_ROOTS`).
`scripts/lib/trrna2_utils.py` locates the vendored repo and weights, runs
`python -m trRNA2.predict` with `cwd=repo/trRosettaRNA2` and
`PYTHONNOUSERSITE=1`, parses `plddt.csv` and summarises output files.

## Tools

| Tool | Form | Notes |
|------|------|-------|
| `predict_structure_from_msa` | sync | full pipeline, internal SS model |
| `predict_single_sequence_structure` | sync | no homologs |
| `predict_secondary_structure` | sync | trRNA2-SS 3-model ensemble |
| `predict_structure_with_custom_ss` | sync | dot_bracket / ct / bpseq / prob |
| `generate_msa` | sync | needs the RNAcentral database |
| `submit_structure_from_msa` | async | |
| `submit_single_sequence_structure` | async | |
| `submit_secondary_structure` | async | |
| `submit_structure_with_custom_ss` | async | |
| `submit_pyrosetta_refinement` | async only | ~5 min for a 49-nt RNA; too slow to block a client |
| `submit_msa_generation` | async | |
| `get_job_status` / `get_job_result` / `get_job_log` / `cancel_job` / `list_jobs` | — | job management |

Synchronous tools carry a 1800 s ceiling. Every tool returns a JSON object
with `status`, the output file paths, and for structure tools the mean
pLDDT parsed from `plddt.csv`.

## Design notes

- **No mock mode.** Unlike the sibling rinalmo and evo2 MCPs, there is no
  `use_mock` switch: every tool runs the real model. A mock path that
  defaults on is a silent-wrong-answer hazard.
- **Script-level containment.** Inputs are validated with
  `resolve_allowed_path`, outputs with `resolve_allowed_directory`, which
  resolves symlinks before `mkdir` so a symlink cannot redirect a write.
- **User-site isolation.** Both the job manager and the prediction helper
  export `PYTHONNOUSERSITE=1`, so the MCP cannot silently depend on
  packages in `~/.local` (which is how the environment gap below went
  unnoticed).

## Pipeline gap this step repaired

The original `nmcp create` run recorded `.pipeline/05_write_scripts_done`
and `.pipeline/06_wrap_mcp_done` without producing any files:
`claude_outputs/step6_output.json` shows the step 6 agent stopping to ask
whether to run step 5 first or build directly from `examples/use_case_*.py`;
no answer was recorded, the orchestrator marked step 6 done and invoked
step 8, which (`claude_outputs/step8_output.json`) found nothing to
document. Step 7 never ran at all. This build takes the second of the two
options the step 6 agent offered — the MCP tools are derived from the
verified `examples/use_case_*.py` scripts.
