"""UC-001: RNA 3D structure prediction from an MSA.

Runs the default trRosettaRNA2 pipeline: internal secondary-structure (SS)
prediction followed by end-to-end 3D structure prediction, on a multi-sequence
A3M alignment.

Usage:
    python examples/use_case_1_structure_from_msa.py \
        --input examples/data/seq.a3m --output examples/output/uc1
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import DATA_DIR, MCP_ROOT, abspath, run_predict


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=str(DATA_DIR / "seq.a3m"), help="input MSA file (A3M format)")
    parser.add_argument("--output", default=str(MCP_ROOT / "examples" / "output" / "uc1"),
                         help="output directory for predicted structure and pLDDT")
    args = parser.parse_args()

    Path(args.output).mkdir(parents=True, exist_ok=True)
    rc = run_predict(["-i", abspath(args.input), "-o", abspath(args.output)])
    sys.exit(rc)


if __name__ == "__main__":
    main()
