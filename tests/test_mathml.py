import json
import subprocess
import sys
import tempfile
import unittest
from html import escape
from pathlib import Path
from xml.etree import ElementTree as ET

from cheatsheet_studio import parse_markdown
from html_audit import audit_html
from math_render import render_math
from renderer import THEMES, render_html

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples" / "math_showcase_demo.md"
NS = "{http://www.w3.org/1998/Math/MathML}"

# Each row requires a structural feature and a specific part of the visible result.
FORMULAS = [
    (r"\frac{-b\pm\sqrt{b^2-4ac}}{2a}", "msqrt", "±"),
    (r"R=\frac{1}{\frac{1}{R_1}+\frac{1}{R_2}}", "mfrac", "R"),
    (r"v=\frac{\Delta x}{\Delta t}", "mfrac", "Δ"),
    (r"F=G\frac{m_1m_2}{r^2}", "msub", "G"),
    (r"E=mc^2", "msup", "c"),
    (r"x_{i+1}=x_i-\eta\nabla f(x_i)", "msub", "∇"),
    (r"T^{\mu}_{\nu}", "msubsup", "ν"),
    (r"a_{i_j}^{k+1}", "msubsup", "j"),
    (r"\sum_{k=1}^n k=\frac{n(n+1)}{2}", "munderover", "∑"),
    (r"n!=\prod_{k=1}^n k", "munderover", "∏"),
    (r"\int_a^b f(x)\,\mathrm{d}x=F(b)-F(a)", "munderover", "∫"),
    (r"\lim_{x\to0}\frac{\sin x}{x}=1", "munder", "→"),
    (r"\sum_i p_i=1", "munder", "∑"),
    (r"\int_0^\infty e^{-x}\,dx=1", "munderover", "∞"),
    (r"\lim_{n\rightarrow\infty}(1+\frac{1}{n})^n=e", "munder", "∞"),
    (r"G=\sqrt[n]{\prod_{i=1}^{n}x_i}", "mroot", "∏"),
    (r"r=\sqrt[3]{\frac{3V}{4\pi}}", "mroot", "π"),
    (r"c=\sqrt{a^2+b^2}", "msqrt", "c"),
    (r"\sigma=\sqrt{\frac{1}{n}\sum_i(x_i-\mu)^2}", "msqrt", "σ"),
    (r"\sin^2\theta+\cos^2\theta=1", "msup", "cos"),
    (r"\tan x=\frac{\sin x}{\cos x}", "mfrac", "tan"),
    (r"\log_b x=\frac{\ln x}{\ln b}", "msub", "ln"),
    (r"f(x)=\exp(-\lambda x)", "mi", "exp"),
    (r"z=\max(0,\min(x,1))", "mrow", "min"),
    (r"\hat{\theta}=\arg\max_\theta L(\theta)", "mover", "arg"),
    (r"\det(AB)=\det(A)\det(B)", "mi", "det"),
    (r"\Pr(A|B)=\frac{\Pr(A\cap B)}{\Pr(B)}", "mfrac", "∩"),
    (r"\gcd(a,b)=\gcd(b,a\mod b)", "mi", "mod"),
    (r"a\equiv b\mod n", "mo", "≡"),
    (r"0\le p\leq1", "mo", "≤"),
    (r"x^2\ge0,\;y^2\geq0", "msup", "≥"),
    (r"x\neq0\implies x^2>0", "mo", "⇒"),
    (r"\sin x\approx x", "mo", "≈"),
    (r"I\propto r^{-2}", "msup", "∝"),
    (r"(a\pm b)(a\mp b)=a^2-b^2", "mo", "∓"),
    (r"\vec{F}=q\vec{v}\times\vec{B}", "mover", "×"),
    (r"W=\vec{F}\cdot\vec{s}", "mover", "⋅"),
    (r"12\div3=4", "mn", "÷"),
    (r"x\leftarrow x-\alpha g", "mo", "←"),
    (r"A=B\iff A\subseteq B\;\text{且}\;B\subseteq A", "mtext", "⇔"),
    (r"x\in A,\;x\notin B", "mo", "∉"),
    (r"\mathbb{N}\subset\mathbb{Z}\subset\mathbb{R}", "mi", "ℝ"),
    (r"\Pr(A\cup B)\le\Pr(A)+\Pr(B)", "mi", "∪"),
    (r"\forall x\in\mathbb{R},\exists y>x", "mo", "∃"),
    (r"\frac{\partial u}{\partial t}=D\nabla^2u", "mfrac", "∂"),
    (r"a\parallel b,\;b\perp c\implies a\perp c", "mo", "⊥"),
    (r"\lfloor x\rfloor\le x\le\lceil x\rceil", "mo", "⌊"),
    (r"\langle u,v\rangle=u^Tv", "msup", "⟩"),
    (r"x_1,\dots,x_n", "msub", "…"),
    (r"1+2+\cdots+n=\frac{n(n+1)}{2}", "mfrac", "⋯"),
    (r"p_1,\ldots,p_k", "msub", "…"),
    (r"\text{误差}=\hat{y}-y", "mtext", "误差"),
    (r"pV=n\mathrm{R}T", "mi", "R"),
    (r"\mathbf{A}\mathbf{x}=\mathbf{b}", "mi", "𝐱"),
    (r"\bar{x}=\frac{1}{n}\sum_i x_i", "mover", "¯"),
    (r"\tilde{x}=x-\bar{x}", "mover", "~"),
    (r"\left(\frac{a}{b}\right)^2=\frac{a^2}{b^2}", "msup", "("),
    (r"\left[\frac{x^2}{2}\right]_0^1", "msubsup", "]"),
    (r"\left\{x\in\mathbb{R}|x>0\right\}", "mo", "{"),
    (r"\Omega=2\pi f", "mi", "Ω"),
    (r"\dfrac{a}{b}+\tfrac{c}{d}", "mfrac", "d"),
    (r"\binom{n}{k}", "mfrac", "("),
    (r"\begin{cases}1&x>0\\0\end{cases}", "mtable", "{"),
    (r"\begin{aligned}y&=x\\&=1\end{aligned}", "mtable", "="),
    (r"\operatorname{Var}(X)", "mi", "Var"),
    (r"\operatorname*{arg\,max}_\theta L", "munder", "arg max"),
    (r"\underset{x}{\min}f", "munder", "min"),
    (r"X_n\overset{d}{\to}X", "mover", "→"),
    (r"A=\{1,2\}", "mo", "}"),
]


class MathMLTests(unittest.TestCase):
    def test_exam_formulas(self):
        self.assertGreaterEqual(len({s for s, _, _ in FORMULAS}), 50)
        source = "\n\n".join(f"${formula}$" for formula, _, _ in FORMULAS)
        errors = []
        html = render_html(parse_markdown(source, "on"), math_mode="on", unsupported_math=errors)
        self.assertEqual(errors, [])
        self.assertEqual(html.count("<math "), len(FORMULAS))
        for source, tag, glyph in FORMULAS:
            with self.subTest(formula=source):
                errors = []
                xml = render_math("$" + source + "$", errors)
                self.assertEqual(errors, [])
                self.assertIn(xml, html)
                root = ET.fromstring(xml)
                self.assertEqual(root.tag, NS + "math")
                self.assertEqual(root.get("display"), "inline")
                self.assertIsNotNone(root.find(".//" + NS + tag))
                self.assertIn(glyph, "".join(root.itertext()))

    def test_child_order_and_nesting(self):
        root = ET.fromstring(render_math(r"$$\sqrt[3]{\frac{x^2_i}{\frac{b}{c}}}$$"))
        self.assertEqual(root.get("display"), "block")
        radicand, index = root.find(NS + "mroot")
        self.assertEqual((radicand.tag, index.text), (NS + "mfrac", "3"))
        scripts, denominator = radicand
        self.assertEqual(scripts.tag, NS + "msubsup")
        self.assertEqual([s.text for s in scripts], ["x", "i", "2"])
        self.assertEqual(denominator.tag, NS + "mfrac")
        for op in ("sum", "prod", "int", "lim"):
            root = ET.fromstring(render_math("$\\" + op + "^b_a$"))
            _, lower, upper = root.find(NS + "munderover")
            self.assertEqual((lower.text, upper.text), ("a", "b"))

    def test_greek_alphabet(self):
        names = "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma tau upsilon phi chi psi omega"
        text = "αβγδεζηθικλμνξοπρστυφχψω"
        for commands, expected in [(names, text), (names.title(), text.upper())]:
            xml = render_math("$\\" + commands.replace(" ", "\\") + "$")
            self.assertEqual("".join(ET.fromstring(xml).itertext()), expected)

    def test_environment_rows_and_alignment(self):
        source = "$$\n\\begin{align*}\na&=b&c&=d\\\\[6pt]\n&=\\dfrac{1}{2}\\\\\n\\end{align*}\n$$"
        errors = []
        table = ET.fromstring(render_math(source, errors)).find(NS + "mtable")
        self.assertEqual(errors, [])
        first, second = table
        self.assertEqual([c.get("style").split(";")[0] for c in first],
                         ["text-align:right", "text-align:left"] * 2)
        self.assertEqual("".join(first.itertext()), "a=bc=d")
        self.assertEqual("".join(second.itertext()), "=12")
        cases = ET.fromstring(render_math(r"$$\begin{cases}1&x>0\\0\end{cases}$$"))
        self.assertEqual([len(row) for row in cases.iter(NS + "mtr")], [2, 1])

    def test_operator_limits_and_stack_order(self):
        for source, tag, expected in (
            (r"$\operatorname*{argmin}_x$", "munder", ["argmin", "x"]),
            (r"$\operatorname{Var}_x$", "msub", ["Var", "x"]),
            (r"$\underset{a}{b}$", "munder", ["b", "a"]),
            (r"$\overset{a}{b}$", "mover", ["b", "a"]),
        ):
            with self.subTest(source=source):
                root = ET.fromstring(render_math(source))
                self.assertEqual([node.text for node in root.find(NS + tag)], expected)

    def test_unpaired_set_braces(self):
        for source, text in ((r"$x=\{1$", "x={1"), (r"$1\}$", "1}"), (r"$\{\{1\}$", "{{1}"),
                             (r"$\{\left.x\right\}\}$", "{x}}")):
            with self.subTest(source=source):
                errors = []
                self.assertEqual("".join(ET.fromstring(render_math(source, errors)).itertext()), text)
                self.assertEqual(errors, [])

    def test_new_commands_escape_html_and_reject_bad_input(self):
        xml = render_math(r"$\operatorname*{<img src=x>}$")
        self.assertNotIn("<img", xml)
        self.assertIn("&lt;img", xml)
        for source in (r"$\begin{aligned}a&=b\end{align*}$", r"$\begin{cases}1$", r"$\underset{a}$",
                       r"$\begin{<img>}x\end{<img>}$"):
            with self.subTest(source=source):
                errors = []
                self.assertEqual(render_math(source, errors), escape(source))
                self.assertEqual(len(errors), 1)

    def test_safe_whole_formula_fallback(self):
        for source in (
            r"$x^2+\begin{pmatrix}1&2\\3&4\end{pmatrix}$",
            "\\[\n\\begin{unknownenv}x&=1\\\\y&=2\\end{unknownenv}\n\\]",
            r"$\sqrt{x}+\bad{<script>alert('oops')</script>}$",
            r"$\frac{a}{\unknown{b}}$", r"$x_{a$", r"$x_1_2$", r"$x^$",
            r"$\frac{a}$", r"$\sqrt[3{x}$", r"$(x]$", r"$x)$", r"$\left(x\right]$",
            r"$\left(x)$", r"$x\right)$", r"$\text{\foo}$",
        ):
            with self.subTest(source=source):
                errors = []
                self.assertEqual(render_math(source, errors), escape(source))
                self.assertEqual([e["source"] for e in errors], [source])
                self.assertTrue(errors[0]["reason"])

    def test_text_and_comparison_escaping(self):
        xml = render_math(r"$a<b\implies\text{<img> \& \$5}$")
        self.assertNotIn("<img>", xml)
        self.assertEqual(ET.fromstring(xml).find(".//" + NS + "mtext").text, "<img> & $5")

    def test_inline_block_and_emphasis(self):
        source = r"""**$a_i*b_j$ 与 \(x^2\)**，\[y\]
$$a$$ 和 $$b$$
\[
\frac{1}{2}
\]"""
        html = render_html(parse_markdown(source, "on"), math_mode="on")
        self.assertEqual(html.count('display="inline">'), 2)
        self.assertEqual(html.count('display="block">'), 4)
        self.assertIn("<strong><math ", html)
        self.assertIn("</math></strong>", html)

    def test_code_prices_and_escapes(self):
        source = r"""价格 $5 和 $10、$100。另有 $3.50 到 $4.20。 \$x\$ 及 \$5
**`$a_b$`** 和 ``$x$``，算 $z$。
~~~python
price = "$p$"
~~~
```
$$\invalid$$
```"""
        errors = []
        html = render_html(parse_markdown(source, "on"), math_mode="on", unsupported_math=errors)
        self.assertEqual(errors, [])
        self.assertEqual(html.count("<math "), 1)
        self.assertIn("<mi>z</mi>", html)
        self.assertIn("价格 $5 和 $10、$100。另有 $3.50 到 $4.20。 $x$ 及 $5", html)
        self.assertIn("<strong><code>$a_b$</code></strong>", html)
        self.assertIn("<code>$x$</code>", html)
        self.assertIn("&quot;$p$&quot;", html)
        self.assertIn(r"<pre><code>$$\invalid$$</code></pre>", html)

    def test_table_money_and_vertical_bars(self):
        source = "价格 | 公式\n---|---\n$5 | $10\n$8 | " + r"\[P(A|B)\]"
        table, = parse_markdown(source, "on")
        self.assertEqual(table.rows[1:], [["$5", "$10"], ["$8", r"\[P(A|B)\]"]])

    def test_price_adjacent_to_inline_math(self):
        source = r"价格 $5 和 $10、$100，计算$x^2$，另有 $ x+y $。 \$x$ 与 $z$"
        html = render_html(parse_markdown(source, "on"), math_mode="on")
        self.assertIn("价格 $5 和 $10、$100，计算<math ", html)
        self.assertEqual(html.count("<math "), 3)
        self.assertIn("$x$ 与 <math ", html)
        self.assertIn("<mi>z</mi>", html)
        self.assertIn("<msup><mi>x</mi><mn>2</mn></msup>", html)

    def test_showcase_all_themes_and_offline_audit(self):
        blocks = parse_markdown(DEMO.read_text(encoding="utf-8"), "on")
        for theme in THEMES:
            with self.subTest(theme=theme):
                errors = []
                html = render_html(blocks, theme=theme, math_mode="on", unsupported_math=errors)
                self.assertEqual(errors, [])
                self.assertEqual(html.count("<math "), 10)
                self.assertTrue(audit_html(html)["ok"])
                self.assertFalse(audit_html(html + '<img src="https://example.org/x">')["ok"])

    def test_cli_audits_and_legacy_output(self):
        source = r""":::formula 正例与回退
条件　$x>0$。**$\frac{1}{x}+\custom{a_b}$**
$$
\begin{unknownenv}a&=b\end{unknownenv}
$$
:::"""
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / "input.md"
            dst = Path(folder) / "out.html"
            src.write_text(source, encoding="utf-8")
            args = [sys.executable, str(ROOT / "cheatsheet_studio.py"), str(src), "-o", str(dst),
                    "--audit", "--audit-json"]
            proc = subprocess.run(args, capture_output=True, text=True, check=True)
            report = json.loads(proc.stdout)
            entries = report["unsupported_math"]
            self.assertEqual([item["source"] for item in entries], [
                r"$\frac{1}{x}+\custom{a_b}$", "$$\n\\begin{unknownenv}a&=b\\end{unknownenv}\n$$",
            ])
            self.assertIn("unsupported_math", report["warnings"][0])
            html = dst.read_text(encoding="utf-8")
            self.assertEqual(html.count("<math "), 1)
            self.assertNotIn("<mfrac>", html)
            for item in entries:
                self.assertIn(escape(item["source"]), html)
                self.assertIn(item["source"], proc.stderr)
                self.assertIn(item["reason"], proc.stderr)
            proc = subprocess.run(args + ["--math=off"], capture_output=True, text=True, check=True)
            self.assertNotIn("unsupported_math", json.loads(proc.stdout))
            self.assertEqual(dst.read_text(encoding="utf-8"), render_html(parse_markdown(source)))

    def test_v120_ai_latex_expansion_python(self):
        formulas = [
            (r"\frac12+\dfrac13+\sqrt2+\sqrt[3]8", "mfrac", "2"),
            (r"\displaystyle\sum\limits_{i=1}^n x_i", "munderover", "∑"),
            (r"\textstyle\int\nolimits_0^1 f(x)\,dx", "munderover", "∫"),
            (r"\bigl(\frac{a}{b}\bigr)+\Big[x\Big]+\bigg\{y\bigg\}+\Bigg|z\Bigg|", "mfrac", "|"),
            (r"\bm{x}+\boldsymbol{\alpha}+\textbf{加粗}", "mtext", "加粗"),
            (r"\dot{x}+\ddot{y}+\widehat{AB}+\widetilde{C}", "mover", "˙"),
            (r"\boxed{E=mc^2}", "menclose", "E"),
            (r"\underbrace{a+b}_{n}+\overbrace{c+d}^{m}", "munder", "⏟"),
            (r"x_n\xrightarrow{d}x", "mover", "→"),
            (r"x_n\xrightarrow[\text{弱}]{P}x", "munderover", "弱"),
            (r"a\equiv b\pmod{n}", "mi", "mod"),
            (r"a=b\tag{1}", "mtext", "(1)"),
            (r"a=b\tag*{*}", "mtext", "(*)"),
            (r"\begin{align}x&=1\\y&=2\end{align}", "mtable", "y"),
            (r"\begin{array}{l|c|r}a&b&c\\d&e&f\end{array}", "mtable", "f"),
            (r"\sec x+\csc x+\cot x+\sinh x+\cosh x+\tanh x+\lg x", "mi", "tanh"),
            (r"\deg f+\dim V+\ker T+\rank A+\tr A+\sgn x+\diag(a,b)", "mi", "diag"),
            (r"\sup_x f+\inf_x g+\liminf_n a_n+\limsup_n b_n", "munder", "limsup"),
            (r"\argmin_\theta L+\argmax_\theta L", "munder", "argmax"),
            (r"\iint_D f+\iiint_\Omega g+\oint_C h+\bigcup_i A_i+\bigcap_i B_i+\bigvee_i p_i+\bigwedge_i q_i", "munder", "∮"),
            (r"x\leqslant y\geqslant z", "mo", "≤"),
            (r"P\Rightarrow Q\Leftarrow R\Leftrightarrow S\Longrightarrow T\Longleftrightarrow U", "mo", "⇔"),
            (r"a\longrightarrow b\longleftarrow c\mapsto d\longmapsto e\leftrightarrow f\uparrow g\downarrow h", "mo", "↦"),
            (r"\emptyset=\varnothing,\;\therefore a\because b", "mo", "∵"),
            (r"f\circ g,\;90^\circ,\;45\degree", "mo", "°"),
            (r"p\wedge q\vee\neg r\lnot s,\;A\oplus B\otimes C\setminus D", "mo", "⊕"),
            (r"A\supset B\supseteq C,\;x\simeq y\cong z,\;a\ll b\gg c", "mo", "≅"),
            (r"x\ast y\star z,\;\triangle ABC,\;\angle A,\;\vdots\;\ddots,\;a\nmid b,\;X\sim N", "mo", "∤"),
        ]
        for tex, tag, glyph in formulas:
            with self.subTest(tex=tex):
                errors = []
                xml = render_math(f"${tex}$", errors)
                self.assertEqual(errors, [], f"failed: {tex} -> {errors}")
                root = ET.fromstring(xml)
                self.assertIsNotNone(root.find(".//" + NS + tag), f"missing <{tag}> in {xml}")
                self.assertIn(glyph, "".join(root.itertext()))
