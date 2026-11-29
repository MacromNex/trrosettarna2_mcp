"""UC-005: RNA 3D structure prediction with custom secondary-structure constraints.

Runs the end-to-end 3D structure prediction while skipping the internal
trRNA2-SS model, instead using a user-supplied secondary structure as a
constraint (dot-bracket, CT, bpseq, or a base-pair probability matrix).

Usage:
    python examples/use_case_5_structure_with_custom_ss.py \
        --input examples/data/seq.a3m --ss examples/data/SS/dot_bracket.dbn \
        --ss-format dot_bracket --output examples/output/uc5
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import DATA_DIR, MCP_ROOT, abspath, run_predict


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=str(DATA_DIR / "seq.a3m"), help="input MSA file (A3M format)")
    parser.add_argument("--ss", default=str(DATA_DIR / "SS" / "dot_bracket.dbn"),
                         help="custom secondary structure file")
    parser.add_argument("--ss-format", default="dot_bracket", choices=["dot_bracket", "ct", "bpseq", "prob"],
                         help="format of the custom SS file")
    parser.add_argument("--output", default=str(MCP_ROOT / "examples" / "output" / "uc5"),
                         help="output directory for predicted structure and pLDDT")
    args = parser.parse_args()

    Path(args.output).mkdir(parents=True, exist_ok=True)
    rc = run_predict(["-i", abspath(args.input), "-o", abspath(args.output),
                       "-ss", abspath(args.ss), "-ss_fmt", args.ss_format])
    sys.exit(rc)


if __name__ == "__main__":
    main()
