# trRosettaRNA2 Examples

Standalone scripts for the six use cases covered by this MCP, plus the demo
data and model weights they run against.

## Scripts

| Script | Use case |
|--------|----------|
| `use_case_1_structure_from_msa.py` | RNA 3D structure prediction from MSA |
| `use_case_2_single_sequence_structure.py` | Single-sequence RNA 3D structure prediction |
| `use_case_3_secondary_structure.py` | RNA secondary structure prediction |
| `use_case_4_msa_generation.py` | MSA generation against RNAcentral |
| `use_case_5_structure_with_custom_ss.py` | Structure prediction with custom SS constraints |
| `use_case_6_pyrosetta_refinement.py` | PyRosetta energy-minimization refinement |

All scripts activate `./env` (see the MCP root `README.md`) and are run as
`python examples/use_case_N_*.py [args]` from the MCP root directory.
`_common.py` is a shared helper (not a use case) that resolves paths to the
repo, model weights, and demo data regardless of the current working
directory.

## Data (`examples/data/`)

| File | Description |
|------|-------------|
| `seq.fasta` | Demo query sequence (from the upstream repo's `example/`) |
| `seq.a3m` | Demo multi-sequence A3M alignment for the same query |
| `seq_single.a3m` | The query sequence alone, in A3M format, for single-sequence prediction |
| `SS/dot_bracket.dbn` | Demo secondary structure in dot-bracket format |
| `SS/CT.ct` | Demo secondary structure in CT format |
| `SS/bpseq.bpseq` | Demo secondary structure in bpseq format |
| `SS/prob.txt` | Demo base-pair probability matrix |

## Models (`examples/models/`)

| Path | Description |
|------|-------------|
| `params/config/model_1.json` | 3D structure model config |
| `params/models/model_1.pth.tar` | 3D structure model weights |
| `params/config_ss/model_{1,2,3}_finetune.json` | SS model configs (3-model ensemble) |
| `params/models_ss/model_{1,2,3}_finetune.pth.tar` | SS model weights (3-model ensemble) |

Downloaded from the upstream release
(`http://yanglab.qd.sdu.edu.cn/trRosettaRNA/download/params_trRNA2.tar.bz2`).
