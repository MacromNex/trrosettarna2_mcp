"""UC-004: MSA generation against RNAcentral.

Wraps `scripts/search_MSA.sh`, which uses BLASTN + Infernal to search a
RNAcentral-derived sequence database for homologs of a query RNA and builds
an A3M alignment usable as input to UC-001/UC-002.

This requires the RNAcentral-derived database downloaded via
`repo/trRosettaRNA2/scripts/download_database.sh <dir>` (~32 GB uncompressed);
it is not bundled with this MCP. Pass its path with --database.

Usage:
    python examples/use_case_4_msa_generation.py \
        --input examples/data/seq.fasta --output examples/output/uc4 \
        --database /path/to/library/rnacentral_99_rep_seq.fasta --cpu 4
"""
import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import DATA_DIR, MCP_ROOT, REPO_DIR, abspath


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=str(DATA_DIR / "seq.fasta"), help="input query sequence (FASTA format)")
    parser.add_argument("--output", default=str(MCP_ROOT / "examples" / "output" / "uc4"),
                         help="output directory for the generated MSA (seq.a3m)")
    parser.add_argument("--database", required=True,
                         help="path to the downloaded RNAcentral-derived database FASTA (see docstring)")
    parser.add_argument("--cpu", type=int, default=4, help="number of CPU cores to use")
    args = parser.parse_args()

    Path(args.output).mkdir(parents=True, exist_ok=True)
    cmd = ["bash", "scripts/search_MSA.sh", abspath(args.input), abspath(args.output),
           abspath(args.database), str(args.cpu)]
    print("Running:", " ".join(cmd))
    result = subprocess.run(cmd, cwd=REPO_DIR)
    sys.exit(result.returncode)


if __name__ == "__main__":
    main()
