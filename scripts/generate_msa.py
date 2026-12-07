#!/usr/bin/env python
"""Build an RNA MSA by searching an RNAcentral-derived database.

Wraps the upstream ``scripts/search_MSA.sh`` (BLASTN + Infernal) and emits
an A3M alignment usable as input to the structure-prediction tools.

The database is not bundled with this MCP (~32 GB uncompressed); fetch it
with ``bash repo/trRosettaRNA2/scripts/download_database.sh <dir>``. If the
database lives outside the MCP directory, add its parent to
TRRNA2_ALLOWED_ROOTS.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.path_utils import resolve_allowed_path  # noqa: E402
from lib.trrna2_utils import (  # noqa: E402
    REPO_DIR,
    check_installation,
    emit_result,
    ensure_fresh_msa_output,
    prepare_output_dir,
    require_input,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="query sequence in FASTA format")
    parser.add_argument("--output", required=True, help="output directory for the generated MSA")
    parser.add_argument("--database", required=True,
                        help="path to the RNAcentral-derived database FASTA")
    parser.add_argument("--cpu", type=int, default=4, help="number of CPU cores")
    parser.add_argument("--result-json", default=None,
                        help="also write the JSON summary to this path")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    check_installation()

    input_path = require_input(args.input)
    out_dir = prepare_output_dir(args.output)
    database = resolve_allowed_path(args.database, must_exist=True)
    ensure_fresh_msa_output(out_dir)

    env = dict(os.environ)
    env["PYTHONNOUSERSITE"] = "1"
    cmd = ["bash", "scripts/search_MSA.sh", str(input_path), str(out_dir),
           str(database), str(args.cpu)]
    print("Running:", " ".join(cmd), flush=True)

    started = time.time()
    returncode = subprocess.run(cmd, cwd=REPO_DIR, env=env).returncode
    elapsed = time.time() - started

    a3m_files = sorted(str(p) for p in out_dir.glob("*.a3m"))
    if returncode != 0:
        emit_result({"status": "error",
                     "error": f"search_MSA.sh exited with code {returncode}",
                     "output_dir": str(out_dir),
                     "a3m_files": a3m_files}, args.result_json)
        return returncode

    n_sequences = None
    if a3m_files:
        with open(a3m_files[0]) as handle:
            n_sequences = sum(1 for line in handle if line.startswith(">"))

    emit_result({
        "status": "success",
        "input_file": str(input_path),
        "database": str(database),
        "output_dir": str(out_dir),
        "a3m_files": a3m_files,
        "n_sequences": n_sequences,
        "cpu": args.cpu,
        "processing_time": elapsed,
    }, args.result_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
