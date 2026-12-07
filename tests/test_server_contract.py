from __future__ import annotations

import inspect
import sys
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from server import (  # noqa: E402
    _structure_args,
    submit_pyrosetta_refinement,
    submit_structure_from_msa,
)


class ServerContractTests(unittest.TestCase):
    def test_only_pyrosetta_refinement_exposes_tmpdir(self) -> None:
        self.assertIn("tmpdir", inspect.signature(submit_pyrosetta_refinement).parameters)
        self.assertNotIn("tmpdir", inspect.signature(submit_structure_from_msa).parameters)

    def test_pyrosetta_structure_args_include_tmpdir(self) -> None:
        args = _structure_args(
            "/tmp/input.a3m",
            "/tmp/output",
            pyrosetta=True,
            fasta_file="/tmp/query.fasta",
            tmpdir="/data1024/macromnex/tmp/trrosettarna2_mcp/pyrosetta",
        )
        self.assertEqual(
            args["tmpdir"],
            "/data1024/macromnex/tmp/trrosettarna2_mcp/pyrosetta",
        )


if __name__ == "__main__":
    unittest.main()
