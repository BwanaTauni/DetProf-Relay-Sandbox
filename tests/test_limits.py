"""W02 LIMITS_PROPAGATE: regression for detprof LIMITS raised in W01."""
from __future__ import annotations

import unittest
from pathlib import Path

from detprof import config

ROOT = Path(__file__).resolve().parents[1]


class LimitsPropagate(unittest.TestCase):
    def test_file_limit_is_450(self):
        self.assertEqual(config.FILE_MAX_LINES, 450)

    def test_func_limit_is_50(self):
        self.assertEqual(config.FUNC_MAX_LINES, 50)

    def test_line_width_limit_is_120(self):
        self.assertEqual(config.FILE_MAX_COLS, 120)

    def test_agent_doc_mentions_new_limits(self):
        text = (ROOT / "AGENT.md").read_text(encoding="utf-8")
        self.assertIn("450/120", text)


if __name__ == "__main__":
    unittest.main()
