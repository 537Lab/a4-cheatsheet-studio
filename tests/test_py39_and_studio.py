"""Run the real CLI under the interpreter doing discovery, including Python 3.9."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import cheatsheet_studio
from measure_layout import DEFAULT_CHROME, resolve_chrome


ROOT = Path(__file__).resolve().parents[1]
STUDIO = ROOT / "studio.html"
CLI = ROOT / "cheatsheet_studio.py"


class CommandTests(unittest.TestCase):
    def test_render_and_audit_math_and_diagrams(self):
        notes = r"""# 传输
:::route 计算时延
$$t=\frac{L}{R}$$
:::fork
丢包？
是 => 重传
否 => 确认
:::
:::
:::flow
发送 -> 等待 -> 确认
:::
:::seq
A <-> B
-> $x_1$
<- ACK
:::"""
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "studio"
            source.write_text(notes, encoding="utf-8")
            output = source.with_suffix(".html")
            proc = subprocess.run(
                [sys.executable, str(CLI), "studio", "-o", str(output), "--math", "on", "--audit-json"],
                cwd=folder, check=True, capture_output=True, text=True,
            )
            self.assertNotIn("unsupported_math", json.loads(proc.stdout))
            html = output.read_text(encoding="utf-8")
            for tag in ("<mfrac>", "<msub>", 'class="dg-fork"', 'class="dg-flow"', 'class="dg-exchange"'):
                self.assertIn(tag, html)
            audit = subprocess.run(
                [sys.executable, str(ROOT / "html_audit.py"), str(output), "--json"],
                check=True, capture_output=True, text=True,
            )
            self.assertTrue(json.loads(audit.stdout)["ok"])

    def test_studio_address_and_optional_open(self):
        with patch("webbrowser.open", return_value=True) as launch, patch("builtins.print") as emit:
            with patch.object(sys, "argv", [str(CLI), "studio"]):
                cheatsheet_studio.main()
            emit.assert_called_once_with(STUDIO.as_uri())
            launch.assert_not_called()
            with patch.object(sys, "argv", [str(CLI), "studio", "--open"]):
                cheatsheet_studio.main()
            launch.assert_called_once_with(STUDIO.as_uri())


class BrowserDiscoveryTests(unittest.TestCase):
    def test_explicit_path_before_environment_before_defaults(self):
        with tempfile.TemporaryDirectory() as folder:
            explicit = Path(folder) / "custom"
            env = Path(folder) / "edge"
            explicit.touch()
            env.touch()
            with patch.dict(os.environ, {"CHROME_BIN": str(env)}):
                self.assertEqual(resolve_chrome(explicit), explicit.resolve())
                self.assertEqual(resolve_chrome(), env.resolve())

    def test_platform_locations_before_path(self):
        install = Path("D:/Apps")
        targets = [
            DEFAULT_CHROME,
            Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
            Path("/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"),
            Path("/Applications/Chromium.app/Contents/MacOS/Chromium"),
            Path("/usr/bin/chromium"),
            Path("/snap/bin/chromium"),
            install / "Microsoft/Edge/Application/msedge.exe",
            install / "Google/Chrome/Application/chrome.exe",
        ]
        with patch.dict(os.environ, {"CHROME_BIN": "", "ProgramFiles": str(install)}), \
                patch("measure_layout.shutil.which") as which:
            for target in targets:
                with self.subTest(target=target), patch.object(Path, "is_file", lambda path: path == target):
                    self.assertEqual(resolve_chrome(), target)
            which.assert_not_called()

    def test_path_and_missing_browser_hint(self):
        with patch.dict(os.environ, {"CHROME_BIN": ""}), patch.object(Path, "is_file", return_value=False):
            for name in ("google-chrome", "msedge", "chromium"):
                binary = str(Path("bin") / name)
                with self.subTest(name=name), patch("measure_layout.shutil.which", side_effect={name: binary}.get):
                    self.assertEqual(resolve_chrome(), Path(binary))
            with patch("measure_layout.shutil.which", return_value=None):
                with self.assertRaisesRegex(FileNotFoundError, "安装.*Chrome.*Edge.*Chromium.*CHROME_BIN"):
                    resolve_chrome()


class OfflineStudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = STUDIO.read_text(encoding="utf-8")

    def test_self_contained_templates_and_math(self):
        self.assertNotRegex(self.html, r"(?i)https?://|<link\b|<script[^>]+\bsrc=|@import\b|url\(|fetch\(")
        for token in ("概率统计", "计算机网络", "法学与管理学", ":::fork", ":::flow", ":::seq",
                      ":::route", ":::trap", "<math ", "<mfrac>", "<msqrt>", "<mtable>", "escapeHTML(source)"):
            self.assertIn(token, self.html)

    def test_print_page_and_hidden_controls(self):
        self.assertRegex(self.html, r"@page\s*\{[^}]*size:\s*A4 portrait;[^}]*margin:\s*0;")
        self.assertRegex(self.html, r"#paper\s*\{[^}]*width: 210mm;[^}]*height: 297mm;[^}]*padding: 7mm;")
        rules = self.html.split("@media print")[1].split("</style>")[0]
        self.assertRegex(rules, r"\.toolbar,\s*\.editor,\s*\.status\s*\{\s*display: none")
        self.assertIn("transform: none !important", rules)
        self.assertIn("window.print()", self.html)

    def test_bounded_fit_measures_each_candidate_and_reports_overflow(self):
        self.assertIn('min="3.0" max="9.5" step="0.05"', self.html)
        self.assertIn("sheet.scrollHeight > area.clientHeight", self.html)
        self.assertIn("已超 1 页，请精简内容", self.html)
        self.assertRegex(self.html, r"#paper\.over\s*\{[^}]*outline:")
        solver = self.html.split("function autoFit()")[1].split("function render()")[0]
        self.assertRegex(solver, re.compile(
            r"while \(lo <= hi\).*Math.floor\(\(lo \+ hi\) / 2\).*sheet.style.fontSize.*"
            r"if \(overflow\(\)\) hi = mid - 1.*lo = mid \+ 1.*font.value = best / 20.*measure\(\)", re.S))

