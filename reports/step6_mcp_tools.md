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


---

## Audit (2026-11-30)

A fresh audit launched the server the way Claude Code actually does -- cwd
set to the *project* directory rather than the MCP directory, and only the
`env` block from `~/.claude.json` in the environment -- then exercised each
tool and its error paths. Four defects were found and fixed.

### 1. GPU selection was not exposed (functional gap)

`trRNA2.predict` takes `-gpu` and defaults it to `0`. Nothing in the wrapper
set it, so every structure prediction pinned to GPU 0: the second A100 was
unreachable through the MCP, and two concurrent structure jobs contended for
one device. `gpu`, `nrows` (`-nrows`) and `num_recycles` (`-nrec`) are now
parameters on all seven structure tools and are echoed back in the result.

Verified: a prediction with `gpu=1` succeeded (pLDDT 0.9137, matching the
GPU 0 result); two jobs submitted concurrently with `gpu=0` and `gpu=1` both
completed, with `nvidia-smi` showing 1147 MiB and 723 MiB in use on the two
devices at the same time.

`nrows` matters independently: `submit_msa_generation` can return ~895,000
sequences and the default caps the network at the first 500.

### 2. `configs/` was dead weight

The six JSON files under `configs/` were referenced by no code path -- the
`config_file` plumbing had been removed earlier when it was found to emit
flags the scripts reject. Config files that look authoritative but change
nothing are a trap, so they were deleted.

### 3. Enum parameters were untyped strings

`ss_format` and the `list_jobs` status filter were plain `str`, so the tool
schema advertised no valid values and a typo failed late inside a
subprocess with an argparse usage dump. Both are now `Literal`, and the
schema carries the enums.

### 4. Relative output paths land in the install directory

A client passing `output_dir="out_rel"` gets `<mcp_root>/out_rel`, because
the job manager runs scripts with the MCP root as cwd -- not an escape (the
containment check still holds) but surprising, and it litters the working
tree. Documented in the README, and `/out_*/` added to `.gitignore`.

### Confirmed sound

- Launch from an unrelated cwd with only the registered env block: 15 tools.
- `/etc/passwd` as input and `/tmp/evil` as output: rejected by containment.
- Missing input file: clean failure, job marked `failed`.
- Unknown job id: `Unknown job: <id>`; `../../etc` as a job id:
  `Invalid job id`.
