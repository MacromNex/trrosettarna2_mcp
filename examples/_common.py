"""Shared path helpers for the trRosettaRNA2 example scripts."""
import sys
from pathlib import Path

MCP_ROOT = Path(__file__).resolve().parent.parent
REPO_DIR = MCP_ROOT / "repo" / "trRosettaRNA2"
PARAMS_DIR = MCP_ROOT / "examples" / "models" / "params"
DATA_DIR = MCP_ROOT / "examples" / "data"


def run_predict(extra_args: list[str]) -> int:
    """Run `python -m trRNA2.predict` from the repo directory with the given args."""
    import subprocess

    cmd = [sys.executable, "-m", "trRNA2.predict", "-mdir", str(PARAMS_DIR)] + extra_args
    print("Running:", " ".join(cmd))
    result = subprocess.run(cmd, cwd=REPO_DIR)
    return result.returncode


def abspath(path: str) -> str:
    """Resolve a user-supplied path to absolute, since predict.py/search_MSA.sh run with cwd=REPO_DIR."""
    return str(Path(path).resolve())
