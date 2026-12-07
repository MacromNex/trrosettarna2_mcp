"""Shared runtime helpers for the trRosettaRNA2 MCP scripts.

Locates the vendored upstream repository and pretrained weights, runs
``python -m trRNA2.predict`` with the correct working directory, and
summarises the files a prediction leaves behind.
"""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np

from .path_utils import resolve_allowed_directory, resolve_allowed_path

MCP_ROOT = Path(__file__).resolve().parents[2]
REPO_DIR = MCP_ROOT / "repo" / "trRosettaRNA2"
PARAMS_DIR = Path(os.environ.get("TRRNA2_PARAMS_DIR", MCP_ROOT / "examples" / "models" / "params"))
DATA_DIR = MCP_ROOT / "examples" / "data"

SS_FORMATS = ("dot_bracket", "ct", "bpseq", "prob")


def default_pyrosetta_tmpdir() -> Path:
    """Return a data-root tmpdir when the caller does not provide one."""
    root = os.environ.get("TRRNA2_TMP_ROOT")
    base = Path(root) if root else MCP_ROOT / "tmp"
    return base / "pyrosetta"


def interpreter() -> str:
    """Python used for the trRNA2 subprocess (this script's own interpreter)."""
    return os.environ.get("TRRNA2_PYTHON", sys.executable)


def check_installation() -> None:
    if not (REPO_DIR / "trRNA2" / "predict.py").is_file():
        raise FileNotFoundError(f"trRosettaRNA2 repository not found at {REPO_DIR}")
    if not (PARAMS_DIR / "models" / "model_1.pth.tar").is_file():
        raise FileNotFoundError(
            f"Pretrained weights not found under {PARAMS_DIR}. Download them with "
            "wget http://yanglab.qd.sdu.edu.cn/trRosettaRNA/download/params_trRNA2.tar.bz2"
        )


def run_predict(extra_args: list[str], log_stream=None) -> int:
    """Run ``python -m trRNA2.predict`` from the repo directory."""
    check_installation()
    cmd = [interpreter(), "-m", "trRNA2.predict", "-mdir", str(PARAMS_DIR)] + extra_args
    env = dict(os.environ)
    # The conda env must not fall back to ~/.local/lib/pythonX.Y/site-packages:
    # several trRNA2 dependencies were previously satisfied from there by accident.
    env["PYTHONNOUSERSITE"] = "1"
    print("Running:", " ".join(cmd), flush=True)
    result = subprocess.run(cmd, cwd=REPO_DIR, env=env,
                            stdout=log_stream, stderr=log_stream)
    return result.returncode


def read_plddt(output_dir: Path) -> dict[str, Any]:
    """Parse plddt.csv written next to the predicted models."""
    plddt_file = output_dir / "plddt.csv"
    if not plddt_file.is_file():
        return {}
    per_residue: list[float] = []
    overall = None
    with plddt_file.open() as handle:
        for row in csv.reader(handle):
            if not row:
                continue
            try:
                value = float(row[-1])
            except ValueError:
                continue
            per_residue.append(value)
    if per_residue:
        overall = sum(per_residue) / len(per_residue)
    return {
        "plddt_file": str(plddt_file),
        "plddt_mean": overall,
        "plddt_n_residues": len(per_residue),
    }


def collect_outputs(output_dir: Path) -> dict[str, Any]:
    """Summarise the artefacts trRNA2 wrote into ``output_dir``."""
    pdbs = sorted(str(p) for p in output_dir.glob("*.pdb"))
    npzs = sorted(str(p) for p in output_dir.glob("*.npz"))
    summary: dict[str, Any] = {
        "output_dir": str(output_dir),
        "pdb_files": pdbs,
        "npz_files": npzs,
        "n_models": len(pdbs),
    }
    summary.update(read_plddt(output_dir))
    return summary


def prepare_output_dir(path: str | Path) -> Path:
    return resolve_allowed_directory(path, create=True)


def require_input(path: str | Path) -> Path:
    return resolve_allowed_path(path, must_exist=True)


def query_length(path: str | Path) -> int:
    """Return the aligned query length from the first sequence record."""
    with Path(path).open() as handle:
        for line in handle:
            if line.startswith(">") or not line.strip():
                continue
            sequence = line.strip()
            return sum(1 for char in sequence if char.isalpha() and char.isupper())
    raise ValueError(f"No query sequence found: {path}")


def normalize_ct_to_prob(ct_path: str | Path, expected_length: int, output_path: str | Path) -> Path:
    """Convert CT constraints to an upper-triangular probability matrix."""
    source = Path(ct_path)
    destination = Path(output_path)
    lines = [line.strip() for line in source.read_text().splitlines() if line.strip()]
    if not lines:
        raise ValueError(f"Empty CT file: {source}")
    try:
        declared_length = int(lines[0].split()[0])
    except (IndexError, ValueError) as exc:
        raise ValueError(f"Invalid CT header: {source}") from exc
    if declared_length != expected_length:
        raise ValueError(
            f"CT length {declared_length} does not match query length {expected_length}"
        )

    matrix = np.zeros((expected_length, expected_length), dtype=np.float32)
    for line in lines[1:]:
        fields = line.split()
        if len(fields) < 6 or not fields[0].isdigit():
            continue
        try:
            index = int(fields[0])
            partner = int(fields[4])
        except ValueError as exc:
            raise ValueError(f"Invalid CT row: {line!r}") from exc
        if partner <= 0:
            continue
        if not (1 <= index <= expected_length and 1 <= partner <= expected_length):
            raise ValueError(f"CT pair index out of range: {index}-{partner}")
        if index == partner:
            raise ValueError(f"CT self-pair is invalid: {index}")
        left, right = sorted((index, partner))
        matrix[left - 1, right - 1] = 1.0

    destination.parent.mkdir(parents=True, exist_ok=True)
    np.savetxt(destination, matrix, fmt="%.0f")
    return destination


def ensure_fresh_msa_output(output_dir: str | Path) -> None:
    """Reject an output directory that already contains an alignment."""
    existing = sorted(Path(output_dir).glob("*.a3m"))
    if existing:
        rendered = ", ".join(str(path) for path in existing)
        raise FileExistsError(
            f"Existing A3M output found ({rendered}); use a fresh output directory"
        )


def emit_result(result: dict[str, Any], result_json: str | None) -> None:
    """Print the result as JSON and, if asked, persist it for the job manager."""
    text = json.dumps(result, indent=2)
    print(text)
    target = result_json or os.environ.get("TRRNA2_RESULT_PATH")
    if target:
        Path(target).parent.mkdir(parents=True, exist_ok=True)
        Path(target).write_text(text)
