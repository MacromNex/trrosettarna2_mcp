from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


REPO_ROOT = Path(__file__).resolve().parents[1]
TEST_ROOT = Path("/data1024/macromnex/tmp/trrosettarna2_mcp/tests")
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.trrna2_utils import default_pyrosetta_tmpdir  # noqa: E402


class PyRosettaTmpdirTests(unittest.TestCase):
    def test_default_is_under_data_root_and_not_dev_shm(self) -> None:
        with patch.dict(os.environ, {"TRRNA2_TMP_ROOT": str(TEST_ROOT / "tmp-root")}, clear=False):
            path = default_pyrosetta_tmpdir()
        self.assertEqual(path, TEST_ROOT / "tmp-root" / "pyrosetta")
        self.assertFalse(str(path).startswith("/dev/shm"))
        self.assertTrue(str(path).startswith("/data1024/"))

    def test_main_passes_tmpdir_to_upstream(self) -> None:
        TEST_ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as temp_dir:
            root = Path(temp_dir)
            output = root / "output"
            tmpdir = root / "refine-tmp"
            entry = REPO_ROOT / "scripts" / "predict_structure.py"
            env = dict(os.environ)
            env["TRRNA2_ALLOWED_ROOTS"] = os.pathsep.join([str(REPO_ROOT), str(root)])
            argv = [
                str(entry),
                "--input",
                str(REPO_ROOT / "examples" / "data" / "seq.a3m"),
                "--output",
                str(output),
                "--pyrosetta",
                "--fasta",
                str(REPO_ROOT / "examples" / "data" / "seq.fasta"),
                "--tmpdir",
                str(tmpdir),
            ]
            with patch.dict(os.environ, env, clear=False), patch.object(sys, "argv", argv):
                import importlib.util

                spec = importlib.util.spec_from_file_location("audit_predict_structure", entry)
                module = importlib.util.module_from_spec(spec)
                assert spec.loader is not None
                spec.loader.exec_module(module)
                with patch.object(module, "run_predict", return_value=0) as run_predict, patch.object(module, "emit_result"):
                    self.assertEqual(module.main(), 0)
            extra = run_predict.call_args.args[0]
            self.assertIn("-tmp", extra)
            self.assertEqual(extra[extra.index("-tmp") + 1], str(tmpdir))

if __name__ == "__main__":
    unittest.main()
