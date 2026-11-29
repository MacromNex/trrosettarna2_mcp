"""UC-002: Single-sequence RNA 3D structure prediction.

Runs the same end-to-end pipeline as UC-001, but the input A3M contains only
the query sequence (no homologs), for targets without a usable MSA.

Usage:
    python examples/use_case_2_single_sequence_structure.py \
        --input examples/data/seq_single.a3m --output examples/output/uc2
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import DATA_DIR, MCP_ROOT, abspath, run_predict


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=str(DATA_DIR / "seq_single.a3m"),
                         help="input single-sequence file in A3M/FASTA format")
    parser.add_argument("--output", default=str(MCP_ROOT / "examples" / "output" / "uc2"),
                         help="output directory for predicted structure and pLDDT")
    args = parser.parse_args()

    Path(args.output).mkdir(parents=True, exist_ok=True)
    rc = run_predict(["-i", abspath(args.input), "-o", abspath(args.output)])
    sys.exit(rc)


if __name__ == "__main__":
    main()
