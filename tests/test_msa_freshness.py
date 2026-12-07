from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.trrna2_utils import ensure_fresh_msa_output  # noqa: E402


TEST_ROOT = Path("/data1024/macromnex/tmp/trrosettarna2_mcp/tests")


class MsaFreshnessTests(unittest.TestCase):
    def test_accepts_empty_output_directory(self) -> None:
        TEST_ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as temp_dir:
            ensure_fresh_msa_output(Path(temp_dir))

    def test_rejects_existing_a3m(self) -> None:
        TEST_ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as temp_dir:
            output = Path(temp_dir)
            (output / "seq.a3m").write_text(">query\nACGU\n", encoding="utf-8")
            with self.assertRaisesRegex(FileExistsError, "fresh output directory"):
                ensure_fresh_msa_output(output)


if __name__ == "__main__":
    unittest.main()
