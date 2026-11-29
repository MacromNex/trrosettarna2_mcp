# Step 3: Use Cases Report

## Scan Information
- **Scan Date**: 2026-11-28
- **Filter Applied**: RNA 3D structure prediction from MSA, single-sequence RNA 3D structure prediction, RNA secondary structure prediction, MSA generation against RNAcentral, structure prediction with custom secondary structure constraints, PyRosetta energy-minimization refinement
- **Python Version**: 3.10 (environment.yml pins `python=3.10`)
- **Environment Strategy**: single (`./env`)

All six use cases below map one-to-one onto the `use_case_filter`; each is
either a direct CLI mode of `trRNA2.predict` (UC-001, 002, 005, 006), a
wrapper around the provided `scripts/search_MSA.sh` (UC-004), or an
extraction of the internal SS-prediction sub-pipeline of `trRNA2.predict`
into a standalone script (UC-003 — there is no separate SS-only entry point
upstream).

---

### UC-001: RNA 3D structure prediction from MSA
- **Description**: Default end-to-end pipeline — trRNA2-SS predicts secondary structure internally, then the 3D structure network predicts the fold from the MSA, followed by a (non-PyRosetta) relaxation pass.
- **Script Path**: `examples/use_case_1_structure_from_msa.py`
- **Complexity**: simple
- **Priority**: high
- **Environment**: `./env`
- **Source**: `trRNA2/predict.py` (default path), README.md "Step 2. Run prediction"

**Inputs:**
| Name | Type | Description | Parameter |
|------|------|-------------|-----------|
| input | file | MSA in A3M format | `--input` |
| output | dir | output directory | `--output` |

**Outputs:**
| Name | Type | Description |
|------|------|-------------|
| model_1_relaxed200.pdb | file | relaxed predicted 3D structure |
| model_1_2D.npz | file | predicted inter-residue geometries + pLDDT |
| plddt.csv | file | per-residue pLDDT confidence |

**Example Usage:**
```bash
python examples/use_case_1_structure_from_msa.py --input examples/data/seq.a3m --output examples/output/uc1
```
**Example Data**: `examples/data/seq.a3m`

---

### UC-002: Single-sequence RNA 3D structure prediction
- **Description**: Same end-to-end pipeline as UC-001, but run with an A3M containing only the query sequence (no homologs) — for targets with no usable MSA.
- **Script Path**: `examples/use_case_2_single_sequence_structure.py`
- **Complexity**: simple
- **Priority**: medium
- **Environment**: `./env`
- **Source**: `trRNA2/predict.py` (same code path; A3M row count is the only difference)

**Inputs:**
| Name | Type | Description | Parameter |
|------|------|-------------|-----------|
| input | file | single-sequence file in A3M/FASTA format | `--input` |
| output | dir | output directory | `--output` |

**Outputs:** same as UC-001.

**Example Usage:**
```bash
python examples/use_case_2_single_sequence_structure.py --input examples/data/seq_single.a3m --output examples/output/uc2
```
**Example Data**: `examples/data/seq_single.a3m`

---

### UC-003: RNA secondary structure prediction
- **Description**: Runs the 3-model trRNA2-SS ensemble alone (no 3D step) to predict a base-pair probability matrix, and derives a CT file from it.
- **Script Path**: `examples/use_case_3_secondary_structure.py`
- **Complexity**: medium
- **Priority**: high
- **Environment**: `./env`
- **Source**: `trRNA2/predict.py` lines ~166-188 (`SSpredictor` ensemble path), `trRNA2/model_ss.py`, `trRNA2/utils_3d/ss_utils.py`

**Inputs:**
| Name | Type | Description | Parameter |
|------|------|-------------|-----------|
| input | file | MSA in A3M format | `--input` |
| output | dir | output directory | `--output` |
| threshold | float | base-pair probability threshold for CT export (default 0.5) | `--threshold` |

**Outputs:**
| Name | Type | Description |
|------|------|-------------|
| ss_prob.txt | file | base-pair probability matrix (L x L) |
| ss.ct | file | derived secondary structure in CT format |

**Example Usage:**
```bash
python examples/use_case_3_secondary_structure.py --input examples/data/seq.a3m --output examples/output/uc3
```
**Example Data**: `examples/data/seq.a3m`

---

### UC-004: MSA generation against RNAcentral
- **Description**: Uses BLASTN + Infernal (bundled binaries in `scripts/bin/`) to search a RNAcentral-derived sequence database for homologs of a query RNA and build an A3M alignment, usable as input to UC-001/002/003/005/006.
- **Script Path**: `examples/use_case_4_msa_generation.py`
- **Complexity**: medium
- **Priority**: high
- **Environment**: `./env` (invokes the repo's `scripts/search_MSA.sh`, which uses its own bundled `scripts/bin/` binaries, not the conda env's Python packages)
- **Source**: `scripts/search_MSA.sh`, README.md "Step 1. Prepare inputs"

**Inputs:**
| Name | Type | Description | Parameter |
|------|------|-------------|-----------|
| input | file | query sequence (FASTA) | `--input` |
| output | dir | output directory for the generated `seq.a3m` | `--output` |
| database | file | RNAcentral-derived database FASTA (not bundled, ~32 GB uncompressed; download via `repo/trRosettaRNA2/scripts/download_database.sh`) | `--database` |
| cpu | int | number of CPU cores | `--cpu` |

**Outputs:**
| Name | Type | Description |
|------|------|-------------|
| seq.a3m | file | generated MSA in A3M format |

**Example Usage:**
```bash
python examples/use_case_4_msa_generation.py --input examples/data/seq.fasta --output examples/output/uc4 --database /path/to/library/rnacentral_99_rep_seq.fasta --cpu 4
```
**Example Data**: `examples/data/seq.fasta`

**Note**: the ~32 GB database download was **not** performed as part of this
setup (out of scope for environment/example verification); the script itself
was reviewed for correctness but not executed end-to-end. Users must run
`download_database.sh`/`download_database_huggingface.sh` first.

---

### UC-005: Structure prediction with custom secondary structure constraints
- **Description**: Runs the end-to-end 3D structure pipeline while skipping the internal trRNA2-SS model, instead constraining the fold with a user-supplied secondary structure (dot-bracket, CT, bpseq, or probability matrix).
- **Script Path**: `examples/use_case_5_structure_with_custom_ss.py`
- **Complexity**: simple
- **Priority**: medium
- **Environment**: `./env`
- **Source**: `trRNA2/predict.py` `-ss`/`-ss_fmt` arguments, README.md "use your custom SS"

**Inputs:**
| Name | Type | Description | Parameter |
|------|------|-------------|-----------|
| input | file | MSA in A3M format | `--input` |
| ss | file | custom SS file | `--ss` |
| ss-format | str | `dot_bracket`\|`ct`\|`bpseq`\|`prob` | `--ss-format` |
| output | dir | output directory | `--output` |

**Outputs:** same as UC-001.

**Example Usage:**
```bash
python examples/use_case_5_structure_with_custom_ss.py --input examples/data/seq.a3m --ss examples/data/SS/dot_bracket.dbn --ss-format dot_bracket --output examples/output/uc5
```
**Example Data**: `examples/data/SS/dot_bracket.dbn` (also available: `CT.ct`, `bpseq.bpseq`, `prob.txt`)

---

### UC-006: PyRosetta energy-minimization refinement
- **Description**: Converts predicted geometric restraints into Rosetta energy terms and generates multiple decoys refined via PyRosetta energy minimization — recommended when the default prediction has steric clashes (clashscore > 20).
- **Script Path**: `examples/use_case_6_pyrosetta_refinement.py`
- **Complexity**: complex
- **Priority**: medium
- **Environment**: `./env` (requires the `pyrosetta` conda package, included in `environment.yml`)
- **Source**: `trRNA2/predict.py` `-pyrosetta` argument group, `trRNA2/folding/utils_cst.py`, `trRNA2/folding/utils_ros.py`, README.md "run the PyRosetta version"

**Inputs:**
| Name | Type | Description | Parameter |
|------|------|-------------|-----------|
| input | file | MSA in A3M format | `--input` |
| fasta | file | query sequence (FASTA); required for PyRosetta mode | `--fasta` |
| output | dir | output directory | `--output` |
| nmodels | int | number of decoys to generate (default 5) | `--nmodels` |
| dcut | float | distance restraint cutoff (default 0.45) | `--dcut` |

**Outputs:**
| Name | Type | Description |
|------|------|-------------|
| model_1_pyrosetta.pdb | file | best-scoring PyRosetta-refined decoy |

**Example Usage:**
```bash
python examples/use_case_6_pyrosetta_refinement.py --input examples/data/seq.a3m --fasta examples/data/seq.fasta --output examples/output/uc6
```
**Example Data**: `examples/data/seq.a3m`, `examples/data/seq.fasta`

---

## Summary

| Metric | Count |
|--------|-------|
| Total Found | 6 |
| Scripts Created | 6 |
| High Priority | 3 |
| Medium Priority | 3 |
| Low Priority | 0 |
| Demo Data Copied | done |

## Demo Data Index

| Source | Destination | Description |
|--------|-------------|-------------|
| `repo/trRosettaRNA2/example/seq.fasta` | `examples/data/seq.fasta` | Demo query sequence |
| `repo/trRosettaRNA2/example/seq.a3m` | `examples/data/seq.a3m` | Demo multi-sequence A3M alignment |
| (derived from `seq.fasta`) | `examples/data/seq_single.a3m` | Single-sequence A3M for UC-002 |
| `repo/trRosettaRNA2/example/SS/*` | `examples/data/SS/*` | Demo SS files in all 4 supported formats |
| upstream release `params_trRNA2.tar.bz2` | `examples/models/params/` | 3D + SS model configs and weights |
