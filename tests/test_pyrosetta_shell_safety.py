from __future__ import annotations

import sys
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.path_utils import validate_shell_safe_path  # noqa: E402


TEST_ROOT = Path("/data1024/macromnex/tmp/trrosettarna2_mcp/tests")


class PyRosettaShellSafetyTests(unittest.TestCase):
    def test_accepts_plain_absolute_path(self) -> None:
        path = Path("/data1024/macromnex/evidence/trrosettarna2_mcp/artifacts/refine")
        self.assertEqual(validate_shell_safe_path(path), path)

    def test_rejects_shell_metacharacters(self) -> None:
        bad = Path("/data1024/macromnex/evidence/trrosettarna2_mcp/artifacts/inject;touch${IFS}PWNED")
        with self.assertRaises(ValueError):
            validate_shell_safe_path(bad)

    def test_rejects_whitespace(self) -> None:
        bad = Path("/data1024/macromnex/evidence/trrosettarna2_mcp/artifacts/output dir")
        with self.assertRaises(ValueError):
            validate_shell_safe_path(bad)

    def test_pyrosetta_script_rejects_unsafe_output_before_upstream(self) -> None:
        TEST_ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as temp_dir:
            root = Path(temp_dir)
            bad_output = root / "inject;touch${IFS}PWNED"
            marker = root / "PWNED"
            env = dict(os.environ)
            env["TRRNA2_ALLOWED_ROOTS"] = os.pathsep.join([str(REPO_ROOT), str(root)])
            completed = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "scripts" / "predict_structure.py"),
                    "--input",
                    str(REPO_ROOT / "examples" / "data" / "seq.a3m"),
                    "--output",
                    str(bad_output),
                    "--pyrosetta",
                    "--fasta",
                    str(REPO_ROOT / "examples" / "data" / "seq.fasta"),
                ],
                cwd=REPO_ROOT,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(completed.returncode, 0)
            self.assertIn("Path is not shell-safe", completed.stderr)
            self.assertFalse(marker.exists())


if __name__ == "__main__":
    unittest.main()
