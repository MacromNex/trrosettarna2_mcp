#!/usr/bin/env python
"""Predict an RNA 3D structure with trRosettaRNA2.

Covers four use cases through one entry point:

* structure from a multi-sequence A3M alignment (default)
* single-sequence prediction (pass an A3M/FASTA holding only the query)
* prediction constrained by a user-supplied secondary structure (--ss)
* PyRosetta energy-minimisation refinement (--pyrosetta, needs --fasta)

Writes the predicted models, the 2D geometry npz and plddt.csv into
--output, and a JSON summary to stdout (and to --result-json if given).
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.path_utils import validate_shell_safe_path  # noqa: E402
from lib.trrna2_utils import (  # noqa: E402
    SS_FORMATS,
    collect_outputs,
    default_pyrosetta_tmpdir,
    emit_result,
    normalize_ct_to_prob,
    prepare_output_dir,
    query_length,
    require_input,
    run_predict,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True,
                        help="input MSA in A3M format (single-sequence A3M/FASTA for no-MSA mode)")
    parser.add_argument("--output", required=True,
                        help="output directory for predicted models, pLDDT and 2D geometry")
    parser.add_argument("--ss", default=None,
                        help="custom secondary structure file; skips the internal trRNA2-SS model")
    parser.add_argument("--ss-format", default="dot_bracket", choices=list(SS_FORMATS),
                        help="format of --ss")
    parser.add_argument("--pyrosetta", action="store_true",
                        help="run PyRosetta restraint-based folding and energy minimisation")
    parser.add_argument("--fasta", default=None,
                        help="query sequence in FASTA format (required with --pyrosetta)")
    parser.add_argument("--tmpdir", default=None,
                        help="PyRosetta scratch directory; defaults to a data-root tmp path")
    parser.add_argument("--nmodels", type=int, default=5,
                        help="number of PyRosetta decoys (only with --pyrosetta)")
    parser.add_argument("--dcut", type=float, default=0.45,
                        help="distance-restraint cutoff (only with --pyrosetta)")
    parser.add_argument("--gpu", type=int, default=0,
                        help="GPU index to run on, or -1 for CPU")
    parser.add_argument("--nrows", type=int, default=500,
                        help="maximum number of MSA rows fed to the network")
    parser.add_argument("--num-recycles", type=int, default=3,
                        help="number of recycling iterations")
    parser.add_argument("--result-json", default=None,
                        help="also write the JSON summary to this path")
    return parser


def main() -> int:
    args = build_parser().parse_args()

    input_path = require_input(args.input)
    output_dir = prepare_output_dir(args.output)
    if args.pyrosetta:
        validate_shell_safe_path(output_dir)

    extra = ["-i", str(input_path), "-o", str(output_dir),
             "-gpu", str(args.gpu), "-nrows", str(args.nrows),
             "-nrec", str(args.num_recycles)]
    mode = "msa"
    ct_temp: Path | None = None

    if args.ss:
        ss_path = require_input(args.ss)
        ss_format = args.ss_format
        if ss_format == "ct":
            ct_temp = output_dir / ".audit_ct_prob.txt"
            ss_path = normalize_ct_to_prob(
                ss_path,
                query_length(input_path),
                ct_temp,
            )
            ss_format = "prob"
        extra += ["-ss", str(ss_path), "-ss_fmt", ss_format]
        mode = "custom_ss"

    if args.pyrosetta:
        if not args.fasta:
            raise SystemExit("--pyrosetta requires --fasta (the query sequence)")
        fasta_path = require_input(args.fasta)
        tmpdir = prepare_output_dir(args.tmpdir or default_pyrosetta_tmpdir())
        validate_shell_safe_path(tmpdir)
        extra += ["-pyrosetta", "-fas", str(fasta_path),
                  "-nm", str(args.nmodels), "-dcut", str(args.dcut),
                  "-tmp", str(tmpdir)]
        mode = "pyrosetta"

    started = time.time()
    try:
        returncode = run_predict(extra)
        elapsed = time.time() - started
    finally:
        if ct_temp is not None:
            ct_temp.unlink(missing_ok=True)

    if returncode != 0:
        emit_result({"status": "error",
                     "error": f"trRNA2.predict exited with code {returncode}",
                     "mode": mode,
                     "output_dir": str(output_dir)}, args.result_json)
        return returncode

    result = {"status": "success", "mode": mode,
              "input_file": str(input_path),
              "gpu": args.gpu, "nrows": args.nrows,
              "num_recycles": args.num_recycles,
              "processing_time": elapsed}
    result.update(collect_outputs(output_dir))
    if args.ss:
        result["secondary_structure_input"] = {"file": str(Path(args.ss).resolve()),
                                               "format": args.ss_format}
    if args.pyrosetta:
        result["pyrosetta"] = {"n_models": args.nmodels, "dcut": args.dcut}
    emit_result(result, args.result_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
