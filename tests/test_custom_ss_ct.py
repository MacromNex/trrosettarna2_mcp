from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.trrna2_utils import normalize_ct_to_prob, query_length  # noqa: E402


TEST_ROOT = Path("/data1024/macromnex/tmp/trrosettarna2_mcp/tests")


def write_ct(path: Path, length: int, pair: tuple[int, int]) -> None:
    left, right = pair
    lines = [str(length)]
    for index in range(1, length + 1):
        partner = right if index == left else left if index == right else 0
        lines.append(f"{index} A 0 {index + 1} {partner} {index}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


class CustomSsCtTests(unittest.TestCase):
    def test_query_length_uses_sequence_columns_not_msa_rows(self) -> None:
        self.assertEqual(query_length(REPO_ROOT / "examples" / "data" / "seq.a3m"), 49)

    def test_normalizes_ct_to_upper_triangle_probability_matrix(self) -> None:
        TEST_ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as temp_dir:
            root = Path(temp_dir)
            ct_path = root / "query.ct"
            output = root / "query_prob.txt"
            write_ct(ct_path, 49, (1, 49))

            result = normalize_ct_to_prob(ct_path, 49, output)
            matrix = np.loadtxt(result)

            self.assertEqual(result, output)
            self.assertEqual(matrix.shape, (49, 49))
            self.assertEqual(matrix[0, 48], 1.0)
            self.assertEqual(matrix[48, 0], 0.0)

    def test_rejects_ct_length_mismatch(self) -> None:
        TEST_ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=TEST_ROOT) as temp_dir:
            root = Path(temp_dir)
            ct_path = root / "query.ct"
            output = root / "query_prob.txt"
            write_ct(ct_path, 71, (1, 71))

            with self.assertRaisesRegex(ValueError, "CT length 71.*query length 49"):
                normalize_ct_to_prob(ct_path, 49, output)


if __name__ == "__main__":
    unittest.main()
