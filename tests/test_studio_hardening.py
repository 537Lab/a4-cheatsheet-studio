"""Targeted hardening tests for studio.html plain-text paste, persistence, and sync."""
from pathlib import Path
import json
import re
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
STUDIO = ROOT / "studio.html"
SITE_INDEX = ROOT / "site" / "index.html"


def _extract_parser_script(html: str) -> str:
    """Extract pure parsing helpers from studio.html without DOM initialization."""
    script = html.split("<script>", 1)[1].split("</script>", 1)[0]
    cut = script.index('const source = document.getElementById("source");')
    return script[:cut]


class StudioHardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = STUDIO.read_text(encoding="utf-8")
        cls.parser_js = _extract_parser_script(cls.html)

    def _run_js(self, cases: dict) -> dict:
        node = shutil.which("node")
        if not node:
            self.skipTest("node is required to execute studio.html parser checks")
        runner = (
            self.parser_js
            + "\nconst input = " + json.dumps(cases, ensure_ascii=False) + ";\n"
            + "const out = {};\n"
            + "for (const [k, v] of Object.entries(input.inline || {})) out[k] = inline(v);\n"
            + "for (const [k, v] of Object.entries(input.markdown || {})) out[k] = markdown(v);\n"
            + "for (const [k, v] of Object.entries(input.cells || {})) out[k] = cells(v);\n"
            + "process.stdout.write(JSON.stringify(out));\n"
        )
        proc = subprocess.run([node, "-e", runner], capture_output=True, text=True, check=True)
        return json.loads(proc.stdout)

    def test_site_index_matches_studio_exactly(self):
        self.assertTrue(SITE_INDEX.is_file())
        self.assertEqual(STUDIO.read_bytes(), SITE_INDEX.read_bytes())

    def test_currency_dollars_not_misparsed_while_valid_math_works(self):
        res = self._run_js({
            "inline": {
                "price_cn": "预算在 $5 到 $10 之间，总价 $100",
                "price_range": "价格 $5-$10，原价 $20/$30",
                "price_tight": "售价$5到$10元",
                "price_plus_math": "花 $5 买 $x+1$ 个",
                "escaped_price": r"成本 \$5，利润 $p \le \alpha$",
                "spaced_open_close": "不是公式 $ x+1 $",
                "valid_all": (
                    r"$x+1$ $n > 1$ $\alpha$ $P(A|B)$ $p \le \alpha$ "
                    r"$e^x$ $\frac{1}{2}$ $2x$ $\sigma > 0$ $90\%$"
                ),
            },
            "cells": {
                "price_row": "| $5 | $10 | $P(A|B)$ |",
            },
        })
        for key in ("price_cn", "price_range", "price_tight", "spaced_open_close"):
            self.assertNotIn("<math ", res[key], key)
        self.assertIn("$5 到 $10", res["price_cn"])
        self.assertIn("$100", res["price_cn"])
        self.assertIn("$5", res["price_plus_math"])
        self.assertEqual(res["price_plus_math"].count("<math "), 1)
        self.assertIn("$5", res["escaped_price"])
        self.assertEqual(res["escaped_price"].count("<math "), 1)
        self.assertEqual(res["valid_all"].count("<math "), 10)
        self.assertIn("<mfrac>", res["valid_all"])
        self.assertIn("<mi>α</mi>", res["valid_all"])
        self.assertEqual(res["price_row"], ["$5", "$10", "$P(A|B)$"])

    def test_spaced_multiplication_not_italic_while_bold_and_italic_work(self):
        res = self._run_js({
            "inline": {
                "mul_num": "计算 2 * 3 * 4 = 24",
                "mul_var": "a * b + c * d",
                "mixed": "**粗体** 和 *斜体*，以及 2 * 3 * 4 和 **a *b* c**",
                "single_italic": "*x* 与 **y**",
                "half_spaced": "a * b* 与 *a * b",
            },
        })
        self.assertNotIn("<em>", res["mul_num"])
        self.assertNotIn("<em>", res["mul_var"])
        self.assertNotIn("<em>", res["half_spaced"])
        self.assertIn("<strong>粗体</strong>", res["mixed"])
        self.assertIn("<em>斜体</em>", res["mixed"])
        self.assertIn("2 * 3 * 4", res["mixed"])
        self.assertIn("<strong>a <em>b</em> c</strong>", res["mixed"])
        self.assertIn("<em>x</em>", res["single_italic"])
        self.assertIn("<strong>y</strong>", res["single_italic"])

    def test_unclosed_display_math_and_mismatched_fences(self):
        res = self._run_js({
            "markdown": {
                "unclosed_eof": "## 第一节\n$$\n\\frac{1}{2}\n后面文字",
                "unclosed_before_heading": "## 第一节\n$$\n\\frac{1}{2}\n\n## 第二节\n重要内容\n\n$$x^2$$",
                "unclosed_before_card": ":::formula 示例\n$$\n\\frac{1}{2}\n:::\n## 后续",
                "fence_backtick": "```text\n~~~\ninside\n```\nafter",
                "fence_tilde": "~~~text\n```\ninside\n~~~\nafter",
                "fence_nested_len": "````md\n```\ninner\n```\n````\nafter",
                "valid_multiline": "$$\n\\frac{1}{2}\n$$",
            },
        })
        # Unclosed $$ must warn gracefully and NOT swallow following headings/cards/content
        self.assertIn("未闭合 $$", res["unclosed_eof"])
        self.assertIn("后面文字", res["unclosed_eof"])
        self.assertIn("未闭合 $$", res["unclosed_before_heading"])
        self.assertIn("<h2>第二节</h2>", res["unclosed_before_heading"])
        self.assertIn("<p>重要内容</p>", res["unclosed_before_heading"])
        self.assertIn('<math display="block">', res["unclosed_before_heading"])
        self.assertIn("未闭合 $$", res["unclosed_before_card"])
        self.assertIn("</section><h2>后续</h2>", res["unclosed_before_card"])
        # Mismatched code fences stay inside their block until matching marker closes them
        self.assertIn("<pre><code>~~~\ninside</code></pre><p>after</p>", res["fence_backtick"])
        self.assertIn("<pre><code>```\ninside</code></pre><p>after</p>", res["fence_tilde"])
        self.assertIn("<pre><code>```\ninner\n```</code></pre><p>after</p>", res["fence_nested_len"])
        self.assertIn('<div class="display"><math display="block"><mrow><mfrac><mrow><mn>1</mn></mrow><mrow><mn>2</mn></mrow></mfrac></mrow></math></div>', res["valid_multiline"])

    def test_overflow_selector_includes_pre_code_table(self):
        fn = self.html.split("function overflow()")[1].split("function measure()")[0]
        match = re.search(r'querySelectorAll\("([^"]+)"\)', fn)
        self.assertIsNotNone(match)
        selectors = {part.strip() for part in match.group(1).split(",")}
        for required in ("pre", "code", "table", ".display", "td", "th", ".diagram"):
            self.assertIn(required, selectors)

    def test_local_storage_autosave_and_md_export_present(self):
        self.assertIn('a4-cheatsheet-studio:draft:v1', self.html)
        self.assertIn("localStorage.setItem(", self.html)
        self.assertIn("localStorage.getItem(", self.html)
        self.assertRegex(self.html, r"try\s*\{[^}]*localStorage\.setItem")
        self.assertRegex(self.html, r"try\s*\{[^}]*localStorage\.getItem")
        self.assertIn('id="export-md"', self.html)
        self.assertIn("导出 .md", self.html)
        self.assertIn("data:text/markdown;charset=utf-8,", self.html)
        self.assertIn("自动保存", self.html)
