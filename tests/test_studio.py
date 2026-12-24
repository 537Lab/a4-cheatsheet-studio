import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from cheatsheet_studio import audit, parse_markdown
from html_audit import audit_html, count_pdf_pages
from renderer import THEMES, render_html

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples" / "ml_exam_demo.md"


class MarkdownTests(unittest.TestCase):
    def test_headings_lists_and_inline(self):
        blocks = parse_markdown("""# A
## B
### C
第一行
第二行 **粗体** *斜体* `a_b_c`
- 甲
- 乙
3. 三
4. 四""")
        self.assertEqual([b.kind for b in blocks], ["h1", "h2", "h3", "p", "ul", "ol"])
        html = render_html(blocks)
        self.assertIn("第一行 第二行 <strong>粗体</strong> <em>斜体</em> <code>a_b_c</code>", html)
        self.assertIn('<ol start="3"><li>三</li>', html)
        self.assertEqual(html.count("<li>"), 4)

    def test_route_table_and_literals(self):
        blocks = parse_markdown(r""":::route 识别
| Cue | Method |
| :--- | ---: |
| $P(A|B)$ | `a|b` |
| x\|y | **Bayes** |
:::""")
        self.assertEqual(blocks[0].kind, "route")
        table, = blocks[0].children
        self.assertEqual(table.rows[1:], [["$P(A|B)$", "`a|b`"], ["x|y", "**Bayes**"]])
        self.assertIn("<th>Cue</th>", render_html(blocks))
        self.assertIn("<td><strong>Bayes</strong></td>", render_html(blocks))

    def test_formula_trap_and_fence(self):
        blocks = parse_markdown(r""":::formula 推导
前提 $x_1*x_2 < y$ 与 \(z_t\)
$$
\sum_i x_i
$$
:::
:::trap 维度
```python
if a < b:
    print("**raw**")
:::
```
:::""")
        self.assertEqual([b.kind for b in blocks], ["formula", "trap"])
        self.assertEqual(blocks[0].children[-1].kind, "math")
        self.assertEqual(blocks[1].children[0].kind, "code")
        html = render_html(blocks)
        self.assertIn("x<sub>1</sub>*x<sub>2</sub> &lt; y", html)
        self.assertIn("z<sub>t</sub>", html)
        self.assertIn("∑<sub>i</sub> x<sub>i</sub>", html)
        self.assertIn("    print(&quot;**raw**&quot;)\n:::</code>", html)
        self.assertIn('class="card trap"', html)

    def test_latex_unicode_conversion_zero_warnings(self):
        blocks = parse_markdown(r"$\alpha=0.125, \beta \le \sqrt{L}, \min(1, \max(0, \log V)), \text{MTU} \times 8 \implies \infty$")
        html = render_html(blocks)
        for sym in ("α=0.125", "β ≤ √(L)", "min(1, max(0, log V))", "MTU × 8 ⇒ ∞"):
            self.assertIn(sym, html)
        self.assertEqual(audit_html(html)["warnings"], [])

    def test_math_escapes_and_keep_pair_visual_fixes(self):
        blocks = parse_markdown("""### 集成学习
| 方法 | 偏差 |
| --- | --- |
| Bagging | 不变 |

- 要点一：$90\\% \\& 5\\%$
- 要点二：$C_{FN}p$""")
        html = render_html(blocks)
        self.assertIn("90% &amp; 5%", html)
        self.assertNotIn(r"\%", html)
        self.assertIn('<div class="keep-pair"><table class="compact-table">', html)
        self.assertNotIn("text-indent: -.4em", html)
        self.assertIn(".math sub { bottom: -.2em; margin-right: .06em; }", html)

    def test_html_audit_catches_defects_and_passes_clean_sheet(self):
        clean_html = render_html(parse_markdown(DEMO.read_text(encoding="utf-8")), cols=3, pages=1, font_pt=7.0)
        clean = audit_html(clean_html)
        self.assertTrue(clean["ok"], clean)
        self.assertEqual(clean["failures"], [])

        bad_html = clean_html.replace("--font-pt: 7.0pt", "--font-pt: 4.8pt").replace(
            "</main>", r'<p>泄漏 \% 与 $x$</p><svg><text>bad</text></svg><link rel="stylesheet" href="https://x"></main>'
        )
        bad = audit_html(bad_html)
        self.assertFalse(bad["ok"])
        joined = "\n".join(bad["failures"])
        for token in ("外部网络依赖", "4.8pt", "SVG 内嵌 <text>", "原始 LaTeX"):
            self.assertIn(token, joined)

        with tempfile.TemporaryDirectory() as folder:
            pdf = Path(folder) / "two_pages.pdf"
            pdf.write_bytes(b"%PDF-1.4\n1 0 obj << /Type /Pages /Count 2 >> endobj\n"
                            b"2 0 obj << /Type /Page >> endobj\n3 0 obj << /Type /Page >> endobj\n%%EOF")
            self.assertEqual(count_pdf_pages(pdf), 2)
            over = audit_html(clean_html, pdf_path=pdf)
            self.assertFalse(over["ok"])
            self.assertIn("超页溢出", over["failures"][0])

    def test_literal_backslashes_in_compact_table(self):
        table, = parse_markdown(r"""范数 | 代码
-- | --
$\|x\|$ | `\|`""")
        self.assertEqual(table.rows[1], [r"$\|x\|$", r"`\|`"])

    def test_unclosed_delimiters(self):
        for source in (":::route missing\nline", "$$\nx", "```\nx", ":::"):
            with self.subTest(source=source), self.assertRaisesRegex(ValueError, "第 1 行"):
                parse_markdown(source)

    def test_escape_all_user_content(self):
        bad = '</title><script>alert("x")</script><img src=x onerror=alert(1)>'
        source = """# BAD
:::trap BAD
**BAD** `BAD`
- BAD
| BAD | b |
| --- | --- |
| BAD | c |
```html
BAD
```
$$BAD$$
:::""".replace("BAD", bad)
        html = render_html(parse_markdown(source))
        self.assertEqual(html.count("<script>"), 1)
        self.assertNotIn("<img", html)
        self.assertEqual(html.count("&lt;script&gt;"), 10)
        self.assertNotIn("innerHTML", html)


class LayoutTests(unittest.TestCase):
    def test_print_and_controls(self):
        html = render_html(parse_markdown(":::formula F\n适用 x\n:::"))
        self.assertIn("@page { size: A4 portrait; margin: 7mm; }", html)
        self.assertRegex(html, r"@media print\s*{\s*\.toolbar\s*{\s*display: none;")
        self.assertIn("-webkit-column-break-inside: avoid;", html)
        self.assertIn("break-after: avoid-column;", html)
        self.assertIn("table-layout: auto;", html)
        self.assertIn("column-span: all;", html)
        self.assertIn('id="pages"', html)
        self.assertIn("repeating-linear-gradient", html)
        self.assertIn("column-count: var(--cols)", html)
        self.assertIn("window.print()", html)
        self.assertIn("getBoundingClientRect()", html)
        self.assertIn("addEventListener('input'", html)
        self.assertNotRegex(html, r"https?://|<link\b|<script\s+src|@import")

    def test_layout_choices(self):
        for cols, theme in zip((2, 3, 4), THEMES):
            with self.subTest(cols=cols, theme=theme):
                html = render_html([], cols, 2, 5.8, theme)
                self.assertIn(f'--cols: {cols}; --font-pt: 5.8pt', html)
                self.assertIn(f'data-theme="{theme}" data-pages="2"', html)
                self.assertIn(f"<option selected>{theme}</option>", html)
                self.assertIn(f"<option selected>{cols}</option>", html)


class AuditTests(unittest.TestCase):
    def test_overflow_and_capacity(self):
        blocks = parse_markdown("- sample\n" * 650)
        result = audit(blocks)
        self.assertGreater(result["usage_percent"], 100)
        self.assertAlmostEqual(result["overflow_percent"], result["usage_percent"] - 100)
        self.assertIn(f'{result["overflow_percent"]:.2f}%', result["warnings"][0])
        self.assertIn("精简", result["warnings"][0])
        larger = audit(blocks, pages=4)
        self.assertEqual(larger["warnings"], [])
        self.assertAlmostEqual(larger["usage_percent"], result["usage_percent"] / 4, delta=.01)
        self.assertLess(audit(blocks, cols=4)["usage_percent"], result["usage_percent"])
        self.assertGreater(audit(blocks, font_pt=8)["usage_percent"], result["usage_percent"])

    def test_font_threshold(self):
        self.assertIn("糊字", audit([], font_pt=5.19)["warnings"][0])
        self.assertEqual(audit([], font_pt=5.2)["warnings"], [])

    def test_missing_conditions(self):
        blocks = parse_markdown(""":::formula 条件概率
$$P(A|B)$$
:::
:::formula 正规方程
- **前提** 满列秩
:::
:::formula 用表格
符号 | 适用条件
--- | ---
X | 独立样本
:::
:::formula 行内
适用于二分类
:::
:::formula 裸式
```
条件
```
:::""")
        warnings = audit(blocks)["warnings"]
        self.assertEqual(len(warnings), 2)
        self.assertIn("裸公式「条件概率」", warnings[0])
        self.assertIn("裸公式「裸式」", warnings[1])

    def test_empty_condition_label(self):
        source = ":::formula 求逆\n**适用条件**：\n$$A^{-1}$$\n:::"
        self.assertIn("裸公式", audit(parse_markdown(source))["warnings"][0])
        filled = source.replace("：", "：$det(A) ≠ 0$")
        self.assertEqual(audit(parse_markdown(filled))["warnings"], [])


class CommandTests(unittest.TestCase):
    def test_demo_end_to_end(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "sheet.html"
            result = subprocess.run(
                [sys.executable, str(ROOT / "cheatsheet_studio.py"), str(DEMO), "-o", str(out),
                 "--cols", "4", "--font-pt", "6.2", "--theme", "ink-blue", "--pages", "2",
                 "--audit", "--audit-json"],
                capture_output=True, text=True, check=True,
            )
            report = json.loads(result.stdout)
            self.assertEqual((report["cols"], report["font_pt"], report["pages"]), (4, 6.2, 2))
            self.assertGreater(report["usage_percent"], 0)
            self.assertEqual(report["warnings"], [])
            self.assertIn("占用率", result.stderr)
            html = out.read_text(encoding="utf-8")
            for part in ('data-theme="ink-blue"', "--cols: 4", "--font-pt: 6.2pt",
                         'class="card route"', 'class="card formula"', 'class="card trap"', "dW = X.T @ G"):
                self.assertIn(part, html)

    def test_reject_invalid_font(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "invalid.html"
            for value in ("0", "nan", "inf", "-1"):
                with self.subTest(value=value):
                    result = subprocess.run(
                        [sys.executable, str(ROOT / "cheatsheet_studio.py"), str(DEMO),
                         "-o", str(out), "--font-pt", value], capture_output=True, text=True,
                    )
                    self.assertEqual(result.returncode, 2)
                    self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
