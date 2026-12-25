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

    def test_paren_delimiters_in_text_and_table_cells(self):
        res = self._run_js({
            "inline": {
                "basic": r"设 \(x_i^2\) 与 $y$，再看 \(P(A|B)\)",
                "code": r"写作 `\(x\)` 即可",
                "escaped": r"原样 \\(x+1\\) 显示",
                "parens": "普通 (括号) 与（中文括号）",
                "unclosed": r"开头 \(a+b 后面 **重点** 和 `code`",
                "unclosed_then_valid": r"开头 \(a 后面 \(b\) 结尾",
                "price": r"花 $5 买 \(x\) 共 $10",
            },
            "cells": {
                "paren_row": r"| 条件 | \(P(A|B)\) | $P(B|A)$ |",
                "unclosed_row": r"| \(a | b |",
                "escaped_row": r"| \\(a | b\\) |",
            },
            "markdown": {
                "table": "| 量 | 公式 |\n| --- | --- |\n" + r"| 条件 | \(P(A|B)\) |",
            },
        })
        self.assertEqual(res["basic"].count("<math "), 3)
        self.assertNotIn("\\(", res["basic"])
        self.assertIn(r"<code>\(x\)</code>", res["code"])
        self.assertEqual(res["escaped"], r"原样 \(x+1\) 显示")
        self.assertEqual(res["parens"], "普通 (括号) 与（中文括号）")
        self.assertEqual(res["unclosed"], r"开头 \(a+b 后面 <strong>重点</strong> 和 <code>code</code>")
        self.assertIn(r"开头 \(a 后面 <math ", res["unclosed_then_valid"])
        self.assertTrue(res["unclosed_then_valid"].endswith("</math> 结尾"))
        self.assertEqual(res["price"].count("<math "), 1)
        self.assertIn("花 $5 买 ", res["price"])
        self.assertIn(" 共 $10", res["price"])
        self.assertEqual(res["paren_row"], ["条件", r"\(P(A|B)\)", "$P(B|A)$"])
        self.assertEqual(res["unclosed_row"], [r"\(a", "b"])
        self.assertEqual(res["escaped_row"], [r"\\(a", r"b\\)"])
        self.assertEqual(res["table"].count("<td>"), 2)
        self.assertEqual(res["table"].count("<math "), 1)

    def test_bracket_display_math_closed_and_unclosed(self):
        half = r'<div class="display"><math display="block"><mrow><mfrac><mrow><mn>1</mn></mrow><mrow><mn>2</mn></mrow></mfrac></mrow></math></div>'
        warning = "（未闭合 \\[）"
        res = self._run_js({
            "markdown": {
                "single": r"\[\frac{1}{2}\]",
                "multi": "\\[\n\\frac{1}{2}\n\\]\n后文",
                "indented": "  \\[\n  \\frac{1}{2}\n  \\]",
                "trailing": r"\[\frac{1}{2}\] 其中 \(n>1\)",
                "linebreak": "\\[\n\\begin{pmatrix}a\\\\[b]\\end{pmatrix}\n\\]",
                "eof": "\\[\n\\frac{1}{2}\n后面文字",
                "heading": "\\[\nx\n\n## 第二节\n重要内容\n\\[y\\]",
                "card": ":::formula 示例\n\\[\nx\n:::\n## 后续",
                "fence": "\\[\nx\n```\n\\]\n```",
                "next_formula": "\\[\nx\n\n\\[\\frac{1}{2}\\]",
            },
        })
        self.assertEqual(res["single"], half)
        self.assertEqual(res["multi"], half + "<p>后文</p>")
        self.assertEqual(res["indented"], half)
        self.assertTrue(res["trailing"].startswith(half + "<p>其中 <math "))
        self.assertIn("<mtable>", res["linebreak"])
        for key in ("eof", "heading", "card", "fence", "next_formula"):
            with self.subTest(key=key):
                self.assertEqual(res[key].count(warning), 1)
        self.assertIn("<p>后面文字</p>", res["eof"])
        self.assertIn("<h2>第二节</h2><p>重要内容</p>", res["heading"])
        self.assertIn('<math display="block"><mrow><mi>y</mi></mrow></math>', res["heading"])
        self.assertIn("</section><h2>后续</h2>", res["card"])
        self.assertIn(r"<pre><code>\]</code></pre>", res["fence"])
        self.assertTrue(res["next_formula"].endswith(half))

    def test_sized_and_paired_delimiters(self):
        res = self._run_js({
            "inline": {
                "both": r"\(\left(\frac{a}{b}\right)^2\)",
                "right_only": r"\(\left.\frac{df}{dx}\right|_{x=0}\)",
                "left_only": r"\(\left\{x\right.\)",
                "norm": r"\(\left\|x\right\|\)",
                "half_open": r"\(\left[0,1\right)\)",
                "words": r"\(\left\lfloor x\right\rfloor+\left\Vert y\right\Vert+\left\vert z\right\vert\)",
                "plain": r"\(\{a\}+\lfloor b\rfloor+\lceil c\rceil+\langle d\rangle\)",
            },
        })
        def fence(char):
            return f'<mo stretchy="true">{char}</mo>'
        self.assertIn("<msup><mrow>" + fence("("), res["both"])
        self.assertIn(fence(")") + "</mrow><mn>2</mn></msup>", res["both"])
        self.assertIn("<msub><mrow><mrow><mfrac>", res["right_only"])
        self.assertIn(fence("|") + "</mrow><mrow><mi>x</mi>", res["right_only"])
        self.assertEqual(res["right_only"].count("stretchy"), 1)
        self.assertIn(fence("{"), res["left_only"])
        self.assertEqual(res["left_only"].count("stretchy"), 1)
        self.assertEqual(res["norm"].count(fence("‖")), 2)
        self.assertIn(fence("["), res["half_open"])
        self.assertIn(fence(")"), res["half_open"])
        for char in "⌊⌋":
            self.assertIn(fence(char), res["words"])
        self.assertEqual(res["words"].count(fence("‖")), 2)
        self.assertEqual(res["words"].count(fence("|")), 2)
        for char in "{}⌊⌋⌈⌉⟨⟩":
            self.assertIn(f"<mo>{char}</mo>", res["plain"])

    def test_math_alphabets(self):
        res = self._run_js({
            "inline": {
                "bb": r"\(\mathbb{CHNPQRZ}+\mathbb{A}+\mathbb R^n\)",
                "bf": r"\(\mathbf{Ax}+\mathbf{12}+\mathbf{\Sigma}+y\)",
                "cal": r"\(\mathcal{NLFOPD}\)",
                "cal_lower": r"\(\mathcal{n}\)",
            },
        })
        for char in "ℂℍℕℙℚℝℤ𝔸":
            self.assertIn(f">{char}</mi>", res["bb"])
        self.assertIn('<msup><mi mathvariant="normal">ℝ</mi><mi>n</mi></msup>', res["bb"])
        for char in "𝐀𝐱𝚺":
            self.assertIn(f">{char}</mi>", res["bf"])
        self.assertIn("<mn>𝟏𝟐</mn>", res["bf"])
        self.assertIn("<mi>y</mi>", res["bf"])
        for char in "𝒩ℒℱ𝒪𝒫𝒟":
            self.assertIn(f">{char}</mi>", res["cal"])
        self.assertEqual(res["cal_lower"], r'<code class="raw">\(\mathcal{n}\)</code>')

    def test_cases_binom_accents_and_symbols(self):
        symbols = {
            r"\propto": "∝", r"\mp": "∓", r"\ldots": "…", r"\perp": "⊥", r"\parallel": "∥",
            r"\varepsilon": "ϵ", r"\varphi": "ϕ", r"\vartheta": "ϑ", r"\vert": "|", r"\Vert": "‖",
        }
        operators = ("arg", "gcd", "mod", "Var", "Cov", "E")
        res = self._run_js({
            "inline": {
                "binom": r"\(\binom{n}{k}\)",
                "overline": r"\(\overline{AB}\)",
                "tilde": r"\(\tilde{x}\)",
                "operatorname": r"\(\operatorname{rank}(A)\)",
                "spaces": r"\(a\qquad b\:c\!d\ e\)",
                "symbols": r"\(" + " ".join(symbols) + r"\)",
                "operators": r"\(" + " ".join("\\" + op for op in operators) + r"\)",
            },
            "markdown": {
                "cases": "\\[\nf(x)=\\begin{cases}\nx^2, & x \\ge 0 \\\\\n-x, & \\text{其他} \\\\\n\\end{cases}\n\\]",
                "cases_dollar": r"$$\begin{cases}1&x>0\\0\end{cases}$$",
            },
        })
        self.assertIn('<mrow><mo>(</mo><mfrac linethickness="0"><mrow><mi>n</mi></mrow><mrow><mi>k</mi></mrow></mfrac><mo>)</mo></mrow>', res["binom"])
        self.assertIn('<mo stretchy="true">¯</mo></mover>', res["overline"])
        self.assertIn("<mo>~</mo></mover>", res["tilde"])
        self.assertIn('<mi mathvariant="normal">rank</mi>', res["operatorname"])
        self.assertEqual(res["spaces"].count("<mspace "), 4)
        for command, char in symbols.items():
            with self.subTest(command=command):
                self.assertIn(f">{char}</m", res["symbols"])
        for op in operators:
            self.assertIn(f'<mi mathvariant="normal">{op}</mi>', res["operators"])
        self.assertIn('<mo stretchy="true">{</mo><mtable>', res["cases"])
        self.assertEqual(res["cases"].count("<mtr>"), 2)
        self.assertEqual(res["cases"].count("<mtd>"), 4)
        self.assertIn("<mtext>其他</mtext>", res["cases"])
        self.assertEqual(res["cases_dollar"].count("<mtd>"), 3)

    def test_text_escapes_html_and_unsupported_math_stays_raw(self):
        attack = "<img src=x onerror=alert(1)>"
        res = self._run_js({
            "inline": {
                "text": r"\(\text{如果 a\%\_\&\{\}\$ 则}\)",
                "edge_space": r"\(x\text{ 当 }y\)",
                "xss_text": r"\(\text{" + attack + r"}\)",
                "xss_operator": r"\(\operatorname{" + attack + r"}\)",
                "xss_raw": r"\(\unknown{" + attack + r"}\)",
                "bad_left": r"\(\left( x\)",
                "bad_delimiter": r"\(\left a x \right)\)",
                "bad_pair": r"\(\lfloor x\)",
                "bad_text": r"\(\text{x\)",
                "deep": r"\(" + "{" * 50000 + r"\)",
            },
            "markdown": {
                "xss_block": "\\[\n\\text{" + attack + "}\n\\]",
                "xss_unclosed": "\\[" + attack,
            },
        })
        self.assertIn("<mtext>如果 a%_&amp;{}$ 则</mtext>", res["text"])
        self.assertIn("<mtext>\u00a0当\u00a0</mtext>", res["edge_space"])
        for key in ("xss_text", "xss_operator", "xss_raw", "xss_block", "xss_unclosed"):
            with self.subTest(key=key):
                self.assertNotIn("<img", res[key])
                self.assertIn("&lt;img", res[key])
        self.assertIn("<mtext>", res["xss_text"])
        for key in ("xss_raw", "bad_left", "bad_delimiter", "bad_pair", "bad_text", "deep"):
            with self.subTest(key=key):
                self.assertTrue(res[key].startswith('<code class="raw">'))
                self.assertNotIn("<math", res[key])

    def test_import_reset_print_hint_and_mobile_note(self):
        self.assertIn('id="import-md">导入 .md</button>', self.html)
        self.assertIn('<input type="file" id="import-file" accept=".md,.txt,text/markdown,text/plain" hidden>', self.html)
        self.assertIn('id="reset-template">恢复默认</button>', self.html)
        # The pristine copy must be taken before saved drafts replace the built-ins.
        self.assertLess(self.html.index("const originals = [...drafts];"), self.html.index("if (!loadState())"))
        importer = self.html.split("importFile.onchange =")[1].split("\n};")[0]
        self.assertRegex(importer, re.compile(
            r"source\.value !== originals\[active\] && !confirm\(.*\) return;.*source\.value = text;.*render\(\);", re.S))
        reset = self.html.split('getElementById("reset-template").onclick =')[1].split("\n};")[0]
        self.assertRegex(reset, re.compile(
            r"if \(!confirm\(.*\) return;.*source\.value = originals\[active\];.*render\(\);", re.S))
        self.assertIn('printButton.title = message || "打印或存为 A4 PDF（弹窗中请选「实际大小」）";', self.html)
        self.assertRegex(self.html, r"(?m)^\.mobile-note \{ display: none; \}")
        screen = self.html.split("@media screen {")[1].split("@page")[0]
        self.assertRegex(screen.split("@media (max-width: 760px)")[1], r"\.mobile-note \{ display: block;")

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
