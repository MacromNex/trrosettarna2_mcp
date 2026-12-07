from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.path_utils import resolve_allowed_directory  # noqa: E402


TEST_ROOT = Path("/data1024/macromnex/tmp/trrosettarna2_mcp/tests")


class OutputSafetyTests(unittest.TestCase):
    def test_rejects_symlinked_output_child(self) -> None:
        TEST_ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as temp_dir:
            root = Path(temp_dir)
            allowed = root / "allowed"
            outside = root / "outside"
            output = allowed / "output"
            allowed.mkdir()
            outside.mkdir()
            output.mkdir()
            target = outside / "escaped.csv"
            (output / "plddt.csv").symlink_to(target)

            with self.assertRaises(ValueError):
                resolve_allowed_directory(output, roots=[allowed], create=True)

            self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
