import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from measure_layout import (
    DEFAULT_CHROME,
    auto_fit_font,
    build_font_candidates,
    build_metrics,
    resolve_chrome,
)

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples" / "ml_exam_demo.md"


class SolverTests(unittest.TestCase):
    def test_font_candidates_grid(self):
        cands = build_font_candidates(5.5, 9.0, 0.25)
        self.assertEqual(len(cands), 15)
        self.assertEqual(cands[0], 5.5)
        self.assertEqual(cands[-1], 9.0)
        self.assertIn(7.25, cands)

    def test_binary_search_finds_largest_fitting_font(self):
        for threshold in (5.5, 6.75, 7.25, 8.5, 9.0):
            with self.subTest(threshold=threshold):
                calls = []

                def fake_measure(pt: float) -> dict:
                    calls.append(pt)
                    over = pt > threshold
                    return build_metrics(
                        font_pt=pt,
                        target_pages=1,
                        actual_pdf_pages=2 if over else 1,
                        dom_data={"column_fill_pct": [88.0, 86.5, 80.2], "horizontal_overflow_elements": []},
                    )

                chosen, metrics = auto_fit_font(fake_measure)
                self.assertEqual(chosen, threshold)
                self.assertTrue(metrics["auto_fit"]["fitted"])
                self.assertFalse(metrics["overflow"])
                self.assertEqual(metrics["actual_pdf_pages"], 1)
                self.assertLessEqual(len(calls), 6)
                self.assertEqual(metrics["auto_fit"]["passes_used"], len(calls))

    def test_binary_search_when_even_minimum_overflows(self):
        calls = []

        def always_overflow(pt: float) -> dict:
            calls.append(pt)
            return build_metrics(
                font_pt=pt,
                target_pages=1,
                actual_pdf_pages=2,
                dom_data={"column_fill_pct": [120.0, 118.0, 110.0], "horizontal_overflow_elements": []},
            )

        chosen, metrics = auto_fit_font(always_overflow)
        self.assertEqual(chosen, 5.5)
        self.assertFalse(metrics["auto_fit"]["fitted"])
        self.assertTrue(metrics["overflow"])
        self.assertEqual(metrics["actual_pdf_pages"], 2)
        self.assertLessEqual(len(calls), 6)

    def test_binary_search_treats_horizontal_overflow_as_failure(self):
        def h_overflow_above_6_5(pt: float) -> dict:
            bad_items = [{"tag": "pre", "reason": "scrollWidth", "scroll_width_px": 300, "client_width_px": 240}] if pt > 6.5 else []
            return build_metrics(
                font_pt=pt,
                target_pages=1,
                actual_pdf_pages=1,
                dom_data={"column_fill_pct": [75.0, 74.0, 70.0], "horizontal_overflow_elements": bad_items},
            )

        chosen, metrics = auto_fit_font(h_overflow_above_6_5)
        self.assertEqual(chosen, 6.5)
        self.assertTrue(metrics["auto_fit"]["fitted"])
        self.assertFalse(metrics["overflow"])
        self.assertEqual(metrics["horizontal_overflow_count"], 0)
        self.assertEqual(metrics["horizontal_overflow_elements"], [])
        self.assertTrue(any(h["horizontal_overflow_count"] == 1 for h in metrics["auto_fit"]["history"]))

    def test_metrics_schema_and_overflow_flag(self):
        clean = build_metrics(
            font_pt=7.0,
            target_pages=1,
            actual_pdf_pages=1,
            dom_data={"column_fill_pct": [90.1, 91.3, 78.0], "horizontal_overflow_elements": [], "cols": 3},
        )
        for key in (
            "font_pt",
            "target_pages",
            "actual_pdf_pages",
            "overflow",
            "column_fill_pct",
            "horizontal_overflow_count",
            "horizontal_overflow_elements",
        ):
            self.assertIn(key, clean)
        self.assertFalse(clean["overflow"])

        page_over = build_metrics(
            font_pt=8.0,
            target_pages=1,
            actual_pdf_pages=2,
            dom_data={"column_fill_pct": [110.0, 108.0, 105.0], "horizontal_overflow_elements": []},
        )
        self.assertTrue(page_over["overflow"])

        horiz_over = build_metrics(
            font_pt=6.5,
            target_pages=1,
            actual_pdf_pages=1,
            dom_data={"column_fill_pct": [70.0, 70.0, 60.0], "horizontal_overflow_elements": [{"tag": "table"}]},
        )
        self.assertTrue(horiz_over["overflow"])
        self.assertEqual(horiz_over["horizontal_overflow_count"], 1)


@unittest.skipUnless(DEFAULT_CHROME.is_file(), "Local Google Chrome not installed")
class ChromeIntegrationTests(unittest.TestCase):
    def test_real_chrome_measure_ml_demo(self):
        self.assertEqual(resolve_chrome(), DEFAULT_CHROME)
        with tempfile.TemporaryDirectory() as folder:
            out_html = Path(folder) / "ml.html"
            out_metrics = Path(folder) / "metrics.json"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "cheatsheet_studio.py"),
                    str(DEMO),
                    "-o",
                    str(out_html),
                    "--cols",
                    "3",
                    "--pages",
                    "1",
                    "--font-pt",
                    "7.0",
                    "--measure",
                    "--metrics-out",
                    str(out_metrics),
                ],
                capture_output=True,
                text=True,
                check=True,
                cwd=str(ROOT),
            )
            self.assertTrue(out_html.is_file())
            self.assertTrue(out_metrics.is_file())
            self.assertIn("PDF 1/1 页", proc.stdout)

            data = json.loads(out_metrics.read_text(encoding="utf-8"))
            self.assertEqual(data["font_pt"], 7.0)
            self.assertEqual(data["target_pages"], 1)
            self.assertEqual(data["actual_pdf_pages"], 1)
            self.assertFalse(data["overflow"])
            self.assertEqual(len(data["column_fill_pct"]), 3)
            self.assertTrue(all(0 < pct <= 105 for pct in data["column_fill_pct"]))
            self.assertEqual(data["horizontal_overflow_elements"], [])
            self.assertEqual(data["horizontal_overflow_count"], 0)


if __name__ == "__main__":
    unittest.main()
