"""Регрессия ядра: боевая утилита site_check по эталонным примерам.

Проверяем обещания формата: эталонные пробы дают точный отчёт байт в байт,
битые пробы — отказ ValueError с префиксом «site_check:», а обход ассетов
сайта в репозитории не находит нарушений.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.nodes import site_check  # noqa: E402  — корень добавлен строкой выше

GOLDEN = ROOT / "fixtures" / "golden" / "site_check"
POISON = ROOT / "fixtures" / "poison" / "site_check"


class CoreRegression(unittest.TestCase):
    """Контракты ядра: эталоны, отказы и чистый обход каталога ассетов."""

    def test_golden_reports_match_bytes(self):
        """Эталонные примеры: отчёт обязан совпасть с .out байт в байт."""
        cases = sorted(GOLDEN.glob("*.in"))
        self.assertTrue(cases, "эталонные примеры не найдены")
        for in_path in cases:
            expected = in_path.with_suffix(".out").read_bytes()
            actual = site_check.run(in_path.read_bytes())
            self.assertEqual(actual, expected, in_path.name)

    def test_poison_probes_refused(self):
        """Битые пробы: отказ ValueError с префиксом «site_check:»."""
        cases = sorted(POISON.glob("*.in"))
        self.assertTrue(cases, "битые пробы не найдены")
        for in_path in cases:
            with self.assertRaises(ValueError) as caught:
                site_check.run(in_path.read_bytes())
            msg = str(caught.exception)
            self.assertTrue(msg.startswith("site_check:"), in_path.name)

    def test_asset_scan_is_clean(self):
        """Обход ассетов сайта: нарушений в репозитории быть не должно."""
        bad = [item["rel"] for item in site_check.scan(ROOT) if item["issues"]]
        self.assertEqual(bad, [], f"нарушения в ассетах: {bad}")


if __name__ == "__main__":
    unittest.main()
