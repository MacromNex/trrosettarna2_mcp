#!/usr/bin/env python
"""Predict RNA secondary structure with the trRNA2-SS model ensemble.

Runs the same three fine-tuned RNAformer models that ``trRNA2.predict``
uses internally before 3D folding, averages their base-pair probability
matrices, and writes the matrix plus a thresholded CT file.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.trrna2_utils import (  # noqa: E402
    PARAMS_DIR,
    REPO_DIR,
    check_installation,
    emit_result,
    prepare_output_dir,
    require_input,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="input MSA in A3M format")
    parser.add_argument("--output", required=True,
                        help="output directory for ss_prob.txt and ss.ct")
    parser.add_argument("--nrows", type=int, default=500,
                        help="maximum number of MSA rows fed to the model")
    parser.add_argument("--threshold", type=float, default=0.5,
                        help="base-pair probability threshold used for the CT file")
    parser.add_argument("--gpu", type=int, default=0, help="GPU index, or -1 for CPU")
    parser.add_argument("--result-json", default=None,
                        help="also write the JSON summary to this path")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    check_installation()

    input_path = require_input(args.input)
    out_dir = prepare_output_dir(args.output)

    sys.path.insert(0, str(REPO_DIR))
    import numpy as np
    import torch

    from trRNA2.model_ss import SSpredictor
    from trRNA2.utils import parse_a3m, read_json
    from trRNA2.utils_3d.ss_utils import save_ss2ct

    use_gpu = torch.cuda.is_available() and args.gpu >= 0
    device = torch.device(f"cuda:{args.gpu}") if use_gpu else torch.device("cpu")

    started = time.time()
    msa = parse_a3m(str(input_path), limit=20000)
    n_rows = int(msa.shape[0])
    msa = torch.from_numpy(msa).to(device)[None]
    with input_path.open() as handle:
        raw_seq = handle.readlines()[1].strip().replace("T", "U").replace("-", "")

    predictions = []
    for index in range(1, 4):
        name = f"model_{index}_finetune"
        config_ss = read_json(f"{PARAMS_DIR}/config_ss/{name}.json")
        model = SSpredictor(dim_2d=config_ss["dim_pair"],
                            layers_2d=config_ss["RNAformer"]["n_block"],
                            config=config_ss, device=device).to(device)
        state = torch.load(f"{PARAMS_DIR}/models_ss/{name}.pth.tar",
                           map_location=device, weights_only=True)
        model.load_state_dict(state)
        model.eval()
        with torch.no_grad():
            predictions.append(model(msa, msa_cutoff=args.nrows).float())
    ss = torch.mean(torch.stack(predictions, dim=0), dim=0).squeeze().cpu().numpy()

    prob_path = out_dir / "ss_prob.txt"
    np.savetxt(prob_path, ss)
    ct_path = out_dir / "ss.ct"
    save_ss2ct(ss, raw_seq, str(ct_path), threshold=args.threshold)

    n_pairs = int((np.triu(ss, k=1) >= args.threshold).sum())
    emit_result({
        "status": "success",
        "input_file": str(input_path),
        "output_dir": str(out_dir),
        "prob_matrix_file": str(prob_path),
        "ct_file": str(ct_path),
        "sequence": raw_seq,
        "sequence_length": len(raw_seq),
        "msa_rows": n_rows,
        "msa_rows_used": min(n_rows, args.nrows),
        "threshold": args.threshold,
        "n_base_pairs": n_pairs,
        "device": str(device),
        "models": 3,
        "processing_time": time.time() - started,
    }, args.result_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
