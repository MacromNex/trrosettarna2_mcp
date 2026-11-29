"""UC-003: RNA secondary structure (SS) prediction.

Runs trRNA2-SS (an ensemble of 3 fine-tuned transformer models) on an MSA to
predict base-pairing probabilities, then saves the base-pair probability
matrix and a derived CT file. This is the same SS sub-pipeline that
`trRNA2.predict` runs internally before 3D structure prediction.

Usage:
    python examples/use_case_3_secondary_structure.py \
        --input examples/data/seq.a3m --output examples/output/uc3
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import DATA_DIR, MCP_ROOT, PARAMS_DIR, REPO_DIR

sys.path.insert(0, str(REPO_DIR))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=str(DATA_DIR / "seq.a3m"), help="input MSA file (A3M format)")
    parser.add_argument("--output", default=str(MCP_ROOT / "examples" / "output" / "uc3"),
                         help="output directory for the SS probability matrix and CT file")
    parser.add_argument("--nrows", type=int, default=500, help="maximum number of MSA rows to use")
    parser.add_argument("--threshold", type=float, default=0.5, help="base-pair probability threshold for the CT file")
    parser.add_argument("--gpu", type=int, default=0, help="GPU index to use (-1 for CPU)")
    args = parser.parse_args()

    import numpy as np
    import torch

    from trRNA2.model_ss import SSpredictor
    from trRNA2.utils import parse_a3m, read_json
    from trRNA2.utils_3d.ss_utils import save_ss2ct

    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)

    device = torch.device(f"cuda:{args.gpu}") if torch.cuda.is_available() and args.gpu >= 0 else torch.device("cpu")

    msa = parse_a3m(args.input, limit=20000)
    msa = torch.from_numpy(msa).to(device)[None]
    raw_seq = open(args.input).readlines()[1].strip().replace("T", "U").replace("-", "")

    print("----------------Predict SS----------------")
    ss_lst = []
    for nm in range(1, 4):
        ss_mname = f"model_{nm}_finetune"
        config_ss = read_json(f"{PARAMS_DIR}/config_ss/{ss_mname}.json")
        ss_model = SSpredictor(dim_2d=config_ss["dim_pair"], layers_2d=config_ss["RNAformer"]["n_block"],
                                config=config_ss, device=device).to(device)
        model_ckpt = torch.load(f"{PARAMS_DIR}/models_ss/{ss_mname}.pth.tar", map_location=device, weights_only=True)
        ss_model.load_state_dict(model_ckpt)
        ss_model.eval()
        with torch.no_grad():
            ss_lst.append(ss_model(msa, msa_cutoff=args.nrows).float())
    ss = torch.mean(torch.stack(ss_lst, dim=0), dim=0).squeeze().cpu().numpy()

    prob_path = out_dir / "ss_prob.txt"
    np.savetxt(prob_path, ss)
    ct_path = out_dir / "ss.ct"
    save_ss2ct(ss, raw_seq, str(ct_path), threshold=args.threshold)

    print(f"Saved base-pair probability matrix to {prob_path}")
    print(f"Saved CT file to {ct_path}")


if __name__ == "__main__":
    main()
