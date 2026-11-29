# Step 7: Integration Test

Run 2026-11-29 on xuxa (2x A100-PCIE-40GB). Each tool was exercised over a
real MCP stdio session — `initialize`, `notifications/initialized`,
`tools/list`, then `tools/call` — not by calling the scripts directly.

## Handshake

| Field | Value |
|-------|-------|
| serverInfo.name | `trRosettaRNA2` |
| fastmcp version | 4.1.8 |
| tools advertised | 16 |

## Tool calls

| Tool | Input | Wall time | Result |
|------|-------|-----------|--------|
| `predict_single_sequence_structure` | `examples/data/seq_single.a3m` | 18 s | `status: success`, 2 PDB + 1 npz, mean pLDDT **0.9137** over 49 residues |
| `predict_secondary_structure` | `examples/data/seq.a3m` | 7 s | `status: success`, `ss_prob.txt` + `ss.ct`, 49 nt, 19 MSA rows, **23 base pairs** at threshold 0.5, device `cuda:0`, 3-model ensemble |
| `predict_structure_with_custom_ss` | `seq.a3m` + `SS/dot_bracket.dbn` | 16 s | `status: success`, mode `custom_ss`, 2 PDB + 1 npz, mean pLDDT **0.9374** |
| `submit_pyrosetta_refinement` | `seq.a3m` + `seq.fasta`, `nmodels=2` | 320 s | job `a64886e5` -> `completed`, `model_1_pyrosetta.pdb` + `model_1_unrelaxed.pdb`, mean pLDDT **0.9204** |
| `get_job_status` / `get_job_result` / `list_jobs` | — | — | status transitions pending -> running -> completed observed; `get_job_result` returned the parsed `result.json` plus a log tail; `list_jobs` listed 7 jobs newest-first |

`generate_msa` / `submit_msa_generation` were **not** run end to end: they
need the RNAcentral-derived database (~32 GB) that is not installed on this
host. The tool is wired and its arguments validate, but no MSA has been
produced through it.

## Claude Code registration

Registered in local scope for the project `/home/xux/Desktop/AgentMCP/NucleicMCP`:

```bash
claude mcp add trrosettarna2 --scope local -- \
  .../trrosettarna2_mcp/env/bin/python .../trrosettarna2_mcp/src/server.py
```

`claude mcp list` from that directory reports `trrosettarna2: Connected`.

## Environment defect found and fixed

The first isolated run failed at import:

```
ModuleNotFoundError: No module named 'absl'
```

`absl-py`, `loguru` and `wrapt` were resolving from
`~/.local/lib/python3.10/site-packages` rather than `./env`, so the earlier
"verified end-to-end" claim in `reports/step3_environment.md` did not hold
under isolation. Fixed with
`PYTHONNOUSERSITE=1 ./env/bin/pip install --no-user absl-py loguru wrapt`
(resolved 2.5.1 / 0.8.0 / 2.5.2). `quick_setup.sh` and the README were
corrected to match, and both the job manager and the prediction helper now
set `PYTHONNOUSERSITE=1` so the leak cannot recur silently.

## Not assessed

- `generate_msa` end-to-end behaviour (database absent).
- Accuracy against reference structures; only pLDDT self-estimates were
  recorded.
- Concurrency: jobs were submitted one at a time, not in parallel across
  both GPUs.

---

## Addendum (2026-11-29): MSA generation verified; tool made submit-only

The RNAcentral database was installed at
`/mnt/data/data_repository/bio-seq/rna/RNAcentral/library/` — 38 GB:
`rnacentral_99_rep_seq.fasta` (23.5 GB, 34,218,812 sequences,
22,505,258,713 letters) plus the pre-built 6-volume BLAST index shipped in
`library.tar.bz2` (9.57 GB compressed). `TRRNA2_ALLOWED_ROOTS` on the
Claude Code entry now lists the MCP directory and the database directory.

### Run 1 — bundled demo query (`examples/data/seq.fasta`, 49 nt)

Completed in 186 s, `status: success`, but `n_sequences: 2` (the query
duplicated). This is the correct answer, not a failure: BLASTN reported
`***** No hits found *****` and Infernal's `cmsearch` ran its full filter
cascade over 34,218,815 targets / 45,010,519,294 residues and reported
`Total CM hits reported: 0`. The demo sequence
(`CCGCCGCGCCAUGCCUGUGGCGG` + `AAA` + the same 23-mer) is a designed
palindromic construct with no natural homologs in RNAcentral.

### Run 2 — natural RNA (yeast tRNA-Phe, 76 nt)

First attempt through the **synchronous** `generate_msa` was **cancelled at
the 1800 s ceiling** — `status: error`, no A3M produced. BLASTN had already
found genuine homologs (`URS000080DE5F`, bits 141, E = 3e-31); the time goes
into aligning the thousands of hits that follow.

Re-run through `submit_msa_generation` with `cpu=32` and no ceiling:

| Field | Value |
|-------|-------|
| job status | `completed` |
| wall time | 2688 s (~45 min) |
| `n_sequences` | **895,307** |
| `seq.a3m` | 105,762,271 bytes |
| first homolog | `URS000080E06E/1-76 tRNA from 1 species` (exact match to the query) |

### Change made as a result

The synchronous `generate_msa` tool was **removed**. An MSA search over
34 M sequences routinely exceeds any ceiling an MCP client will tolerate, so
MSA generation is now submit-only, matching the existing treatment of
PyRosetta refinement. The server advertises **15 tools** (was 16);
`submit_msa_generation` is the sole entry point and its docstring states why.
Backup of the previous server: `src/server.py.bak-20261129`.

### Status of the earlier "not assessed" items

- `generate_msa` end-to-end — **now assessed**, as above.
- Accuracy against reference structures — still not assessed.
- Concurrency across both GPUs — still not assessed.
