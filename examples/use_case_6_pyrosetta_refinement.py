"""UC-006: PyRosetta energy-minimization refinement.

Runs the PyRosetta version of structure prediction: predicted geometric
restraints (distances/orientations) are converted into Rosetta energy terms,
and multiple decoys are generated and refined via energy minimization. Useful
when the default (non-PyRosetta) prediction shows steric clashes.

Requires the query FASTA file in addition to the MSA.

Usage:
    python examples/use_case_6_pyrosetta_refinement.py \
        --input examples/data/seq.a3m --fasta examples/data/seq.fasta \
        --output examples/output/uc6
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import DATA_DIR, MCP_ROOT, abspath, run_predict


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=str(DATA_DIR / "seq.a3m"), help="input MSA file (A3M format)")
    parser.add_argument("--fasta", default=str(DATA_DIR / "seq.fasta"), help="query sequence (FASTA format)")
    parser.add_argument("--output", default=str(MCP_ROOT / "examples" / "output" / "uc6"),
                         help="output directory for predicted structures")
    parser.add_argument("--nmodels", type=int, default=5, help="number of decoys to generate")
    parser.add_argument("--dcut", type=float, default=0.45, help="cutoff of distance restraints")
    args = parser.parse_args()

    Path(args.output).mkdir(parents=True, exist_ok=True)
    rc = run_predict([
        "-i", abspath(args.input), "-o", abspath(args.output), "-pyrosetta", "-fas", abspath(args.fasta),
        "-nm", str(args.nmodels), "-dcut", str(args.dcut),
    ])
    sys.exit(rc)


if __name__ == "__main__":
    main()
