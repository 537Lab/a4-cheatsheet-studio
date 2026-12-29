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
            + "for (const [k, v] of Object.entries(input.normalize || {})) out[k] = normalizeAI(v);\n"
            + "for (const [k, v] of Object.entries(input.norm_md || {})) out[k] = markdown(normalizeAI(v));\n"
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
                "price_tight_plus_math": "成本$100，利润$x+1$",
                "price_tight_cn_unit": "价格$100元，折扣$0.8$",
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
        self.assertIn("成本$100，利润<math ", res["price_tight_plus_math"])
        self.assertEqual(res["price_tight_plus_math"].count("<math "), 1)
        self.assertIn("价格$100元，折扣<math ", res["price_tight_cn_unit"])
        self.assertEqual(res["price_tight_cn_unit"].count("<math "), 1)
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
            r"\epsilon": "ϵ", r"\varepsilon": "ε", r"\phi": "ϕ", r"\varphi": "φ", r"\vartheta": "ϑ", r"\vert": "|", r"\Vert": "‖",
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

    def test_fraction_variants_operators_and_stacks(self):
        res = self._run_js({
            "inline": {
                "frac": r"\(\frac{a}{b}\)",
                "dfrac": r"\(\dfrac{a}{b}\)",
                "tfrac": r"\(\tfrac{a}{b}\)",
                "star": r"\(\operatorname*{arg\,max}_{\theta} L\)",
                "star_both": r"\(\operatorname*{lim}_a^b x\)",
                "plain": r"\(\operatorname{Var}_x\)",
                "under": r"\(\underset{x\in A}{\max}\)",
                "over": r"\(A\overset{d}{\to}B\)",
                "xss": r"\(\operatorname*{<img src=x>}\)",
                "missing": r"\(\underset{a}\)",
            },
            "markdown": {
                "star_block": r"$$\operatorname*{arg\,max}_{\theta} L$$",
                "star_both_block": r"$$\operatorname*{lim}_a^b x$$",
            },
        })
        self.assertEqual(res["dfrac"], res["frac"])
        self.assertEqual(res["tfrac"], res["frac"])
        self.assertIn('<munder><mi mathvariant="normal">arg max</mi><mrow><mi>θ</mi></mrow></munder>', res["star_block"])
        self.assertIn('<munderover><mi mathvariant="normal">lim</mi>', res["star_both_block"])
        self.assertIn('<msub><mi mathvariant="normal">arg max</mi><mrow><mi>θ</mi></mrow></msub>', res["star"])
        self.assertIn('<msubsup><mi mathvariant="normal">lim</mi>', res["star_both"])
        self.assertIn('<msub><mi mathvariant="normal">Var</mi>', res["plain"])
        self.assertIn('<munder><mrow><mi mathvariant="normal">max</mi></mrow><mrow><mi>x</mi>', res["under"])
        self.assertIn("<mover><mrow><mo>→</mo></mrow><mrow><mi>d</mi></mrow></mover>", res["over"])
        self.assertNotIn("<img", res["xss"])
        self.assertIn("&lt;img", res["xss"])
        self.assertTrue(res["missing"].startswith('<code class="raw">'))

    def test_aligned_environments(self):
        res = self._run_js({
            "markdown": {
                "aligned": "$$\n\\begin{aligned}\nf(x) &= (x+1)^2 \\\\[6pt]\n&= \\dfrac{a}{b} \\\\\n\\end{aligned}\n$$",
                "star": "\\[\n\\begin{align*}a&=b&c&=d\\\\e&=f\\end{align*}\n\\]",
                "nested": r"$$\begin{aligned}f&=\begin{cases}1&x\\0\end{cases}\end{aligned}$$",
                "mismatch": r"$$\begin{aligned}a&=b\end{align*}$$",
                "xss": r"$$\begin{aligned}\text{<img src=x>}&=1\end{aligned}$$",
            },
        })
        opening = '<mtable class="aligned" displaystyle="true">'
        for key, rows, cells in (("aligned", 2, 4), ("star", 2, 6), ("nested", 3, 5)):
            with self.subTest(key=key):
                self.assertIn(opening, res[key])
                self.assertEqual(res[key].count("<mtr>"), rows)
                self.assertEqual(res[key].count("<mtd>"), cells)
        self.assertIn("<mtr><mtd><mrow></mrow></mtd>", res["aligned"])
        self.assertNotIn("<mn>6</mn>", res["aligned"])
        self.assertIn('<code class="raw">', res["mismatch"])
        self.assertNotIn("<img", res["xss"])

    def test_set_braces_paired_and_alone(self):
        res = self._run_js({
            "inline": {
                "set": r"$\{1, 2, 3\}$",
                "nested": r"$\{\{1\},2\}^2$",
                "open": r"$x=\{1$",
                "close": r"$1\}$",
                "open_then_pair": r"$\{\{1\}$",
                "sized": r"$\left\{x\right.$",
                "sized_inside": r"$\{\left.x\right\}+1\}$",
            },
            "markdown": {
                "cell": r"$$\begin{aligned}\{a&b\}\end{aligned}$$",
            },
        })
        alone = '<mo stretchy="false">{}</mo>'.format
        self.assertIn("<mrow><mo>{</mo><mrow><mn>1</mn>", res["set"])
        self.assertIn("<msup><mrow><mo>{</mo>", res["nested"])
        self.assertIn(alone("{"), res["open"])
        self.assertIn(alone("}"), res["close"])
        self.assertIn(alone("{") + "<mrow><mo>{</mo>", res["open_then_pair"])
        self.assertIn('<mo stretchy="true">{</mo>', res["sized"])
        self.assertIn("<mrow><mo>{</mo><mrow><mrow>", res["sized_inside"])
        self.assertIn(alone("{"), res["cell"])
        self.assertIn(alone("}"), res["cell"])

    def test_page_break_markers(self):
        mark = '<hr class="pagebreak">'
        res = self._run_js({
            "markdown": {
                "equals": "甲\n===\n乙",
                "comment": "甲\n<!-- pagebreak -->\n乙",
                "named": "甲\n---page---\n乙",
                "divider": "甲\n---\n乙",
                "code": "```\n===\n```",
                "unclosed_math": "$$\nx\n===\n乙",
            },
        })
        for key in ("equals", "comment", "named"):
            self.assertEqual(res[key], "<p>甲</p>" + mark + "<p>乙</p>", key)
        self.assertNotIn(mark, res["divider"])
        self.assertEqual(res["code"], "<pre><code>===</code></pre>")
        self.assertTrue(res["unclosed_math"].endswith(mark + "<p>乙</p>"))

    def _measure_pages(self, pages: int, blocks: list) -> dict:
        """Run the real paging code on stub blocks of (kind, height) and pages 100 high."""
        node = shutil.which("node")
        if not node:
            self.skipTest("node is required to execute studio.html paging checks")
        paging = "function duplex()" + self.html.split("function duplex()")[1].split("function autoFit()")[0]
        runner = r"""
const blocks = INPUT.map(([kind, h]) => ({
  h, home: null, textContent: "", matches: s => s.split(", ").includes(kind), getClientRects: () => [{height: h}],
  remove() { if (this.home) this.home.children.splice(this.home.children.indexOf(this), 1); this.home = null; },
  get nextSibling() { return this.home.children[this.home.children.indexOf(this) + 1] ?? null; }
}));
const pageCount = PAGES, over = Array(Math.max(2, pageCount)).fill(false), currentCols = () => "1";
const faces = over.map((_, i) => ({
  name: `第 ${i + 1} 页`,
  paper: {classList: {toggle: (_, on) => { over[i] = on; }}},
  area: {clientHeight: 100, clientWidth: 100, getBoundingClientRect: () => ({bottom: 100})},
  sheet: {
    style: {}, children: [], scrollWidth: 100,
    get firstChild() { return this.children[0] ?? null; },
    insertBefore(block, next) {
      block.remove();
      this.children.splice(next ? this.children.indexOf(next) : this.children.length, 0, block);
      block.home = this;
    },
    replaceChildren() { for (const block of [...this.children]) block.remove(); },
    get scrollHeight() { return this.children.reduce((sum, b) => sum + b.h, 0); },
    getBoundingClientRect() { return {bottom: this.scrollHeight}; },
    querySelectorAll: () => []
  }
}));
const font = {value: "8.5"}, usage = {classList: {toggle() {}}}, printButton = {};
const document = {getElementById: () => ({})};
""".replace("INPUT", json.dumps(blocks)).replace("PAGES", str(pages)) + paging + r"""
measure();
process.stdout.write(JSON.stringify({
  usage: usage.textContent, over, disabled: printButton.disabled, counts: faces.map(f => f.sheet.children.length)
}));
"""
        proc = subprocess.run([node, "-e", runner], capture_output=True, text=True, check=True)
        return json.loads(proc.stdout)

    def test_page_split_and_independent_overflow(self):
        mark = (".pagebreak", 0)
        cases = (
            # pages, blocks, blocks per page, status, red frames
            (1, [("p", 40), ("p", 40)], [2, 0], "1 页 · 已用 80%", [False, False]),
            (1, [("p", 60), ("p", 60)], [2, 0], "已超 1 页，请精简内容", [True, False]),
            (2, [], [0, 0], "2 页 · 已用 0%", [False, False]),
            (2, [("p", 40)] * 3, [2, 1], "2 页 · 已用 60%", [False, False]),
            # A heading or a formula lead-in moves over with what follows it.
            (2, [("p", 80), ("h2", 10), ("p", 40)], [1, 2], "2 页 · 已用 65%", [False, False]),
            (2, [("p", 90), ("p", 5), (".display", 20)], [1, 2], "2 页 · 已用 58%", [False, False]),
            (2, [("p", 10), mark, ("p", 20)], [1, 2], "2 页 · 已用 15%", [False, False]),
            (2, [("p", 10), mark, ("p", 120)], [1, 2], "2 页 · 已用 65% · 第 2 页已超页，请精简内容", [False, True]),
            (2, [("p", 120), mark, ("p", 10)], [1, 2], "2 页 · 已用 65% · 第 1 页已超页，请精简内容", [True, False]),
            # Pages fill evenly instead of leaving the last ones empty.
            (4, [("p", 10)] * 20, [5] * 4, "4 页 · 已用 50%", [False] * 4),
            (8, [("p", 45)] * 16, [2] * 8, "8 页 · 已用 90%", [False] * 8),
            # Text after a manual break shares the pages that are left; breaks beyond the last page do nothing.
            (3, [("p", 30), mark] + [("p", 30)] * 4, [1, 3, 2], "3 页 · 已用 50%", [False] * 3),
            (2, [("p", 10), mark, ("p", 10), mark, ("p", 10)], [1, 4], "2 页 · 已用 15%", [False, False]),
        )
        for pages, blocks, counts, status, over in cases:
            with self.subTest(pages=pages, blocks=blocks):
                res = self._measure_pages(pages, blocks)
                self.assertEqual(res["counts"], counts)
                self.assertEqual(res["usage"], status)
                self.assertEqual(res["over"], over)
                self.assertEqual(res["disabled"], any(over))

    def test_page_and_margin_controls(self):
        group = self.html.split('id="pages"')[1].split("</div>")[0]
        self.assertEqual(re.findall(r'<button aria-pressed="(\w+)" value="(\d)">(\d)</button>', group),
                         [("true" if n == 1 else "false", str(n), str(n)) for n in range(1, 9)])
        self.assertRegex(self.html, r'<button id="fit"[^>]*>自动铺满</button>')
        self.assertIn('<option value="7">标准 7mm</option><option value="5">较窄 5mm</option><option value="4">紧凑 4mm</option>', self.html)
        self.assertIn("padding: var(--pad, 7mm);", self.html)
        save = self.html.split("function saveState()")[1].split("function loadState()")[0]
        self.assertIn("pages: String(pageCount)", save)
        self.assertIn("pad: pad.value", save)
        # Older saves have neither field and keep the defaults in the markup.
        load = self.html.split("function loadState()")[1].split("function duplex()")[0]
        self.assertIn("setPages(saved.pages);", load)
        self.assertIn('if (["1", "2", "3", "4", "5", "7", "9"].includes(String(saved.pad))) setPad(String(saved.pad));', load)
        solver = self.html.split("function autoFit()")[1].split("function render(")[0]
        self.assertLess(solver.index("paginate();"), solver.index("if (overflow())"))
        rules = self.html.split("@media print")[1].split("</style>")[0]
        self.assertIn(".paper-face:has(+ .paper-face:not([hidden])) { break-after: page; }", rules)

    def test_file_drop_shares_the_guarded_import(self):
        self.assertIn("source.ondrop = importFile.onchange = async event => {", self.html)
        self.assertIn('event.dataTransfer.types.includes("Files")', self.html)
        self.assertIn('source.classList.add("dragging");', self.html)
        self.assertIn("textarea.dragging {", self.html)

    def test_import_print_hint_and_mobile_note(self):
        self.assertRegex(self.html, r'id="import-md"[^>]*>导入</button>')
        self.assertIn('<input type="file" id="import-file" accept=".md,.txt,text/markdown,text/plain" hidden>', self.html)
        # Whatever replaces the whole text first moves the user's notes to the list of earlier ones.
        importer = self.html.split("importFile.onchange =")[1].split("\n};")[0]
        self.assertRegex(importer, re.compile(r"replaceNotes\(text\);.*render\(\);", re.S))
        replace = self.html.split("function replaceNotes(text) {")[1].split("\n}")[0]
        self.assertLess(replace.index("keepNotes();"), replace.index("source.value = text;"))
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
        self.assertRegex(self.html, r'id="export-md"[^>]*>导出</button>')
        self.assertIn("data:text/markdown;charset=utf-8,", self.html)
        self.assertIn("自动保存", self.html)

    def test_normalize_ai_realistic_outputs(self):
        deepseek = (
            "\ufeff<think>\n用户要整理概率论速查，先列出重点。\n</think>\n\n"
            "好的，已为你整理如下：\n\n"
            "```markdown\n"
            "# 概率论速查\n"
            "## 3. 条件概率\n"
            "- 公式：$$P(A|B)=\\frac{P(A\\cap B)}{P(B)}$$\n"
            "$$E(X)=\\mu$$，其中 $\\sigma > 0$，预算 $50 到 $100。\n"
            "1、第一条\n"
            "（2）第二条\n"
            "(3) 第三条\n"
            "• 项目一\n"
            "· 项目二\n"
            "```text\n"
            "<think>代码里保留</think>\n"
            "```\n"
            "```\n\n"
            "祝你考试顺利！\n"
            "如需调整请随时告诉我。\n"
        )
        unclosed = (
            "以下是整理好的高数速查：\n"
            "~~~md\n"
            "# 高数速查\n"
            "当 $ x^2 + 1 $ 时，有 \\[f(x)=\\frac12\\] 其中 $x>0$。\n"
            "价格 $ 50 $ 不动，区间 $ 5 - $ 10 也不动。\n"
        )
        res = self._run_js({"normalize": {"deepseek": deepseek, "unclosed": unclosed}})
        ds = res["deepseek"]
        self.assertNotIn("\ufeff", ds)
        self.assertNotIn("用户要整理概率论速查", ds)
        self.assertIn("<think>代码里保留</think>", ds)
        self.assertNotIn("好的，已为你整理如下", ds)
        self.assertNotIn("祝你考试顺利", ds)
        self.assertNotIn("如需调整请随时告诉我", ds)
        self.assertFalse(ds.startswith("```markdown"))
        self.assertIn("## 3. 条件概率", ds)
        self.assertIn("- 公式：\n$$P(A|B)=\\frac{P(A\\cap B)}{P(B)}$$", ds)
        self.assertIn("$$E(X)=\\mu$$\n其中 $\\sigma > 0$", ds)
        self.assertIn("$50 到 $100", ds)
        for line in ("1. 第一条", "2. 第二条", "3. 第三条", "- 项目一", "- 项目二"):
            self.assertIn(line, ds)

        uc = res["unclosed"]
        self.assertNotIn("以下是整理好的高数速查", uc)
        self.assertFalse(uc.startswith("~~~md"))
        self.assertIn("$x^2 + 1$", uc)
        self.assertIn("\\[f(x)=\\frac12\\]\n其中 $x>0$", uc)
        self.assertIn("$ 50 $", uc)
        self.assertIn("$ 5 - $ 10", uc)

    def test_v120_markdown_extensions(self):
        md = (
            "## 1. 极限与导数\n"
            "## 一、积分法\n"
            "## 第一章 总览\n"
            "## 普通标题\n"
            "#### 四级标题\n"
            "##### 五级标题\n"
            "###### 六级标题\n"
            "> 普通引用第一行\n"
            "> 普通引用第二行\n"
            "\n"
            "> 易错：洛必达前先判 0/0 型\n"
            "\n"
            "易错：独立不等于不相关（正态除外）\n"
            "---\n"
            "***\n"
            "| 项 | 内容 |\n"
            "| --- | --- |\n"
            "| 换行 | 甲<br>乙<br/>丙<br />丁 |\n"
            "| 代码 | `<br>` |\n"
            "$$x^2$$，其中 $x>0$\n"
        )
        res = self._run_js({"markdown": {"doc": md}})
        html = res["doc"]
        self.assertIn('<h2 class="numbered">1. 极限与导数</h2>', html)
        self.assertIn('<h2 class="numbered">一、积分法</h2>', html)
        self.assertIn('<h2 class="numbered">第一章 总览</h2>', html)
        self.assertIn("<h2>普通标题</h2>", html)
        self.assertIn("<h3>四级标题</h3>", html)
        self.assertIn("<h3>五级标题</h3>", html)
        self.assertIn("<h3>六级标题</h3>", html)
        self.assertNotIn("####", html)
        self.assertIn('<blockquote class="quote"><p>普通引用第一行<br>普通引用第二行</p></blockquote>', html)
        self.assertIn('<blockquote class="quote trap"><p>易错：洛必达前先判 0/0 型</p></blockquote>', html)
        self.assertIn('<section class="card trap"><header>易错提醒</header><p>独立不等于不相关（正态除外）</p></section>', html)
        self.assertEqual(html.count('<hr class="rule">'), 2)
        self.assertNotIn('<hr class="pagebreak">', html)
        self.assertIn("<td>甲<br>乙<br>丙<br>丁</td>", html)
        self.assertIn("<td><code>&lt;br&gt;</code></td>", html)
        self.assertIn('<div class="display"><math display="block"><mrow><msup><mi>x</mi><mn>2</mn></msup></mrow></math></div><p>其中 <math display="inline">', html)
        self.assertNotIn("未闭合", html)

    def test_v120_ai_latex_and_4_cheatsheet_stress(self):
        cases = {
            "shorthand": r"$\frac12 + \dfrac13 + \sqrt2 + \sqrt[3]8$",
            "hints": r"$\displaystyle\sum\limits_{i=1}^n x_i + \textstyle\int\nolimits_0^1 f(x)\,dx$",
            "big": r"$\bigl(\frac{a}{b}\bigr) + \Big[x\Big] + \bigg\{y\bigg\} + \Bigg|z\Bigg|$",
            "bold_accents": r"$\bm{x} + \boldsymbol{\alpha} + \textbf{粗} + \dot{x} + \ddot{y} + \widehat{AB} + \widetilde{C}$",
            "box_brace": r"$$\boxed{E=mc^2} + \underbrace{a+b}_{n} + \overbrace{c+d}^{m}$$",
            "arrow_mod_tag": r"$$x_n \xrightarrow{d} x + x_n \xrightarrow[\text{弱}]{P} x + a \equiv b \pmod{n} \tag{1}$$",
            "envs": r"$$\begin{align}x&=1\\y&=2\end{align}$$ $$\begin{array}{l|c|r}a&b&c\\d&e&f\end{array}$$",
            "ops": r"$\sec x + \csc x + \cot x + \sinh x + \cosh x + \tanh x + \lg x + \deg f + \dim V + \ker T + \rank A + \tr A + \sup_x + \inf_x + \liminf_n + \limsup_n + \argmin_\theta + \argmax_\theta + \sgn x + \diag(a,b)$",
            "large": r"$\iint_D + \iiint_\Omega + \oint_C + \bigcup_i + \bigcap_i + \bigvee_i + \bigwedge_i$",
            "syms": r"$x\leqslant y\geqslant z \Rightarrow \Leftarrow \Leftrightarrow \Longrightarrow \Longleftrightarrow \longrightarrow \longleftarrow \mapsto \longmapsto \leftrightarrow \uparrow \downarrow \emptyset \varnothing \therefore \because f\circ g 90^\circ 45\degree p\wedge q\vee\neg r\lnot s A\oplus B\otimes C\setminus D \supset \supseteq \simeq \cong \ll \gg \ast \star \triangle \angle \vdots \ddots \nmid \sim$",
        }
        sheets = {
            "prob": (
                "```markdown\n# 概率论速查\n## 1. 条件与贝叶斯\n- 公式：$$P(A|B)=\\frac{P(A\\cap B)}{P(B)}$$\n"
                "易错：条件概率 $P(A|B)$ 与 $P(B|A)$ 不可混用。\n"
                "1、期望：$\\displaystyle E[X]=\\sum\\limits_i x_i p_i$\n"
                "2、方差：$D(X) = E[X^2] - (E[X])^2 \\geqslant 0$\n"
                "3、收敛：$X_n \\xrightarrow{P} X$，$X_n \\xrightarrow{d} X$\n"
                "---\n"
                "## 2. 常见分布\n| 分布 | 期望 | 方差 |\n| --- | --- | --- |\n"
                "| 正态 | $\\mu$ | $\\sigma^2$ |\n| 指数 | $1/\\lambda$ | $1/\\lambda^2$ |\n"
                "```"
            ),
            "calc": (
                "<think>整理微积分</think>\n好的，整理如下：\n# 高等数学微积分\n"
                "## 一、极限与微分\n"
                "#### 重要极限\n"
                "$$\\lim_{x\\to 0}\\frac{\\sin x}{x}=1$$，其中 $x \\neq 0$。\n"
                "$$\\boxed{\\int_a^b f(x)\\,dx = F(b)-F(a)}$$\n"
                "$$\\iint_D f(x,y)\\,dx\\,dy + \\oint_C P\\,dx+Q\\,dy$$\n"
                "\\begin{align}f'(x)&=\\sec^2 x - \\csc^2 x\\\\g'(x)&=\\sinh x + \\cosh x\\end{align}\n"
                "祝你高分！\n"
            ).replace("\\begin{align}", "$$\\begin{align}").replace("\\end{align}", "\\end{align}$$"),
            "linalg": (
                "# 线性代数\n## 第一章 矩阵与空间\n"
                "- 秩与零度：$\\rank(A)+\\dim(\\ker A)=n$\n"
                "- 迹与特征值：$\\tr(A)=\\sum\\limits_{i=1}^n \\lambda_i$\n"
                "- 分块矩阵：$$\\begin{array}{c|c}A&B\\\\C&D\\end{array}$$\n"
                "- 向量与正交：$\\bm{x}^T \\bm{y}=0 \\iff \\bm{x} \\perp \\bm{y}$，$\\boldsymbol{\\alpha}\\in\\mathbb{R}^n$\n"
                "> 注意：矩阵乘法一般不满足交换律，即 $AB \\neq BA$。\n"
                "| 性质 | 说明 |\n| --- | --- |\n| 对称 | $A^T=A$<br>特征值为实数 |\n"
            ),
            "discrete": (
                "# 离散数学与算法\n## 1. 逻辑与集合\n"
                "• 摩根律：$\\neg(p\\wedge q)\\equiv \\lnot p\\vee\\neg q$\n"
                "• 集合：$\\emptyset=\\varnothing$，$A\\setminus B$，$A\\oplus B$\n"
                "• 推导：$p\\Longrightarrow q$，$\\therefore q$，$\\because p$\n"
                "## 2. 数论与最优化\n"
                "（1）同余：$a\\equiv b\\pmod{m}$，$a\\nmid b$\n"
                "（2）最优解：$\\theta^*=\\argmin_\\theta \\mathcal{L}(\\theta)$，$\\limsup_{n\\to\\infty} a_n \\geqslant \\liminf_{n\\to\\infty} a_n$\n"
                "（3）复杂度：$T(n)=\\underbrace{c+\\cdots+c}_{\\log n}=O(\\log n)$\n"
                "（4）三角形：$\\triangle ABC$ 中 $\\angle A=60^\\circ$，$\\frac12 ab\\sin C$\n"
            ),
        }
        res = self._run_js({"norm_md": {**cases, **sheets}})
        for key, html in res.items():
            with self.subTest(case=key):
                self.assertNotIn('<code class="raw">', html, f"raw math leak in {key}: {html}")
                self.assertNotIn("####", html, key)
                self.assertNotIn("&lt;br&gt;", html, key)
        self.assertIn('<mrow class="boxed">', res["box_brace"])
        self.assertIn('<mtable class="aligned"', res["envs"])
        self.assertIn('<mtable class="array"', res["envs"])
        self.assertIn("font-weight:bold", res["bold_accents"])
        # Inline limits sit beside the operator so they cannot push text lines apart.
        self.assertIn("<msub>", res["ops"])
        self.assertIn("<msubsup>", res["hints"])
        for key in ("ops", "hints", "large"):
            self.assertNotIn("<munder", res[key], key)
        for sheet_key in sheets:
            self.assertNotIn("<p>&gt;", res[sheet_key], sheet_key)
            self.assertNotIn("<p>```", res[sheet_key], sheet_key)

    def test_v120_ui_and_controls_present(self):
        for token in (
            'id="copy-ai-prompt"', 'id="paste-ai"', 'id="rescue"',
            'id="print-tip"', 'id="mathml-banner"', 'id="copy-fallback"',
            '<option value="9">宽松 9mm</option>', 'id="examples-toggle"',
            '<label for="source">我的笔记</label>', 'id="new-blank"', 'scaleDisplayMath',
            'replaceEditorText', 'selectSectionByIndex', 'h2.numbered::before',
        ):
            self.assertIn(token, self.html, token)
