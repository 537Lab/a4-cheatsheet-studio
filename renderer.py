"""Self-contained print layout and safe rendering for the supported Markdown subset."""
from html import escape
import re

from math_render import INLINE_TOKEN, render_math

THEMES = ("bw-print", "ink-blue", "high-contrast")
VERBATIM = r"`[^`\n]+`|\$\$[^\n]+?\$\$|\$[^$\n]+\$|\\\(.+?\\\)"
EMPHASIS = re.compile(r"\*\*.+?\*\*|(?<!\w)__.+?__(?!\w)|\*[^*]+?\*|(?<!\w)_[^_]+?_(?!\w)")
INLINE = re.compile(VERBATIM + "|" + EMPHASIS.pattern)


MATH_SCRIPT = re.compile(r"([_^])(?:\{([^{}\n]+)\}|([A-Za-z0-9+\-]))")
LATEX_TEXT = re.compile(r"\\(?:text|mathrm|mathbf|operatorname)\{([^{}\n]+)\}")
LATEX_SQRT = re.compile(r"\\sqrt\{([^{}\n]+)\}")
LATEX_OP = re.compile(r"\\(min|max|log|ln|exp|sin|cos|tan|arg|lim|det|Pr|gcd|mod)(?![A-Za-z])")
LATEX_SYMBOLS = (
    (r"\implies", "⇒"), (r"\iff", "⇔"), (r"\rightarrow", "→"), (r"\leftarrow", "←"),
    (r"\to", "→"), (r"\le", "≤"), (r"\leq", "≤"), (r"\ge", "≥"), (r"\geq", "≥"),
    (r"\neq", "≠"), (r"\approx", "≈"), (r"\times", "×"), (r"\cdot", "·"),
    (r"\pm", "±"), (r"\infty", "∞"), (r"\parallel", "∥"),
    (r"\lfloor", "⌊"), (r"\rfloor", "⌋"), (r"\lceil", "⌈"), (r"\rceil", "⌉"),
    (r"\sum", "∑"), (r"\prod", "∏"), (r"\int", "∫"), (r"\partial", "∂"),
    (r"\notin", "∉"), (r"\in", "∈"), (r"\subseteq", "⊆"), (r"\subset", "⊂"),
    (r"\cup", "∪"), (r"\cap", "∩"), (r"\forall", "∀"), (r"\exists", "∃"),
    (r"\alpha", "α"), (r"\beta", "β"), (r"\gamma", "γ"), (r"\delta", "δ"),
    (r"\epsilon", "ε"), (r"\varepsilon", "ε"), (r"\theta", "θ"), (r"\lambda", "λ"),
    (r"\mu", "μ"), (r"\pi", "π"), (r"\rho", "ρ"), (r"\sigma", "σ"),
    (r"\tau", "τ"), (r"\phi", "φ"), (r"\omega", "ω"), (r"\Delta", "Δ"),
    (r"\Sigma", "Σ"), (r"\Omega", "Ω"), (r"\Phi", "Φ"), (r"\Pi", "Π"),
)
LATEX_CMD_RE = re.compile("|".join(re.escape(k) + r"(?![A-Za-z])" for k, _ in LATEX_SYMBOLS))
LATEX_CMD_MAP = dict(LATEX_SYMBOLS)


def format_math(token: str) -> str:
    """Strip outer LaTeX delimiters and render Unicode math & super/subscripts safely without CDN."""
    body = token.strip()
    if body.startswith("$$") and body.endswith("$$") and len(body) > 4:
        body = body[2:-2].strip()
    elif body.startswith(r"\[") and body.endswith(r"\]") and len(body) > 4:
        body = body[2:-2].strip()
    elif body.startswith(r"\(") and body.endswith(r"\)") and len(body) > 4:
        body = body[2:-2].strip()
    elif body.startswith("$") and body.endswith("$") and len(body) > 2:
        body = body[1:-1].strip()
    body = body.replace(r"\%", "%").replace(r"\&", "&").replace(r"\#", "#")
    body = LATEX_TEXT.sub(r"\1", body)
    body = LATEX_SQRT.sub(r"√(\1)", body)
    body = LATEX_OP.sub(r"\1", body)
    body = LATEX_CMD_RE.sub(lambda m: LATEX_CMD_MAP[m[0]], body)
    escaped = escape(body)
    return MATH_SCRIPT.sub(
        lambda m: f"<{'sup' if m[1] == '^' else 'sub'}>{m[2] or m[3]}</{'sup' if m[1] == '^' else 'sub'}>",
        escaped,
    )


def inline(text, pattern=INLINE):
    parts = []
    start = 0
    for match in pattern.finditer(text):
        parts.append(escape(text[start:match.start()]))
        token = match[0]
        if token.startswith("`"):
            parts.append(f"<code>{escape(token[1:-1])}</code>")
        elif token.startswith(("$", "\\")):
            parts.append(f'<span class="math">{format_math(token)}</span>')
        elif token.startswith(("**", "__")):
            parts.append(f"<strong>{inline(token[2:-2], pattern)}</strong>")
        else:
            parts.append(f"<em>{inline(token[1:-1], pattern)}</em>")
        start = match.end()
    parts.append(escape(text[start:]))
    return "".join(parts)


def render_blocks(blocks, math_mode="off", unsupported_math=None):
    def format_inline(text):
        if math_mode == "off":
            return inline(text)

        # Protect entire formulas and code spans from Markdown emphasis, even
        # inside **bold**. Restore in order without re-parsing generated HTML.
        fragments = []

        def protect(match):
            token = match[0]
            if ticks := match["ticks"]:
                code = token[len(ticks):-len(ticks)]
                fragments.append(f"<code>{escape(code)}</code>")
            elif token == r"\$":
                fragments.append("$")
            elif token == "\\\\":
                fragments.append(token)
            else:
                fragments.append(render_math(token, unsupported_math))
            return "\0"

        masked = INLINE_TOKEN.sub(protect, text.replace("\0", "\ufffd"))
        rendered = inline(masked, EMPHASIS)
        tokens = iter(fragments)
        return re.sub("\0", lambda _: next(tokens), rendered)

    parts = []
    i = 0
    while i < len(blocks):
        block = blocks[i]
        kind = block.kind
        if kind in ("route", "formula", "trap"):
            label = {"route": "题型", "formula": "公式", "trap": "注意"}[kind]
            parts.append(f'<section class="card {kind}"><header><b>{label}</b> '
                         f'{format_inline(block.text)}</header>{render_blocks(block.children, math_mode, unsupported_math)}</section>')
        elif kind == "fork":
            branches = "".join(
                f"<div><strong>{format_inline(label)}</strong><b>→</b><span>{format_inline(result)}</span></div>"
                for label, result in block.rows
            )
            parts.append(f'<div class="dg-fork"><div><strong>{format_inline(block.text)}</strong></div>{branches}</div>')
        elif kind == "flow":
            steps = "".join(
                f'<div>{"<b>→</b>" if i_step else ""}<span>{format_inline(step)}</span></div>'
                for i_step, step in enumerate(block.rows[0])
            )
            parts.append(f'<div class="dg-flow">{steps}</div>')
        elif kind == "exchange":
            (left, right), *messages = block.rows
            rows = [f"<div><strong>{format_inline(left)}</strong><strong>{format_inline(right)}</strong></div>"]
            for direction, message in messages:
                a, b = ("●", "→") if direction == "->" else ("←", "●")
                rows.append(f"<div><b>{a}</b><span>{format_inline(message)}</span><b>{b}</b></div>")
            parts.append(f'<div class="dg-exchange">{"".join(rows)}</div>')
        elif kind == "table":
            header, *rows = block.rows
            titles = "".join(f"<th>{format_inline(c)}</th>" for c in header)
            body = "".join("<tr>" + "".join(f"<td>{format_inline(c)}</td>" for c in row) + "</tr>" for row in rows)
            cls = ' class="compact-table"' if len(rows) <= 6 else ""
            table_html = f"<table{cls}><thead><tr>{titles}</tr></thead><tbody>{body}</tbody></table>"
            nxt = blocks[i + 1] if i + 1 < len(blocks) else None
            if nxt and nxt.kind in ("ul", "ol") and len(nxt.children) <= 4:
                start = f' start="{nxt.start}"' if nxt.kind == "ol" and nxt.start != 1 else ""
                list_html = f"<{nxt.kind}{start}>{render_blocks(nxt.children, math_mode, unsupported_math)}</{nxt.kind}>"
                parts.append(f'<div class="keep-pair">{table_html}\n{list_html}</div>')
                i += 2
                continue
            parts.append(table_html)
        elif kind == "code":
            parts.append(f"<pre><code>{escape(block.text)}</code></pre>")
        elif kind == "math":
            content = render_math(block.text, unsupported_math) if math_mode == "on" else format_math(block.text)
            parts.append(f'<div class="math display">{content}</div>')
        elif kind in ("ul", "ol"):
            start = f' start="{block.start}"' if kind == "ol" and block.start != 1 else ""
            parts.append(f"<{kind}{start}>{render_blocks(block.children, math_mode, unsupported_math)}</{kind}>")
        else:
            parts.append(f"<{kind}>{format_inline(block.text)}</{kind}>")
        i += 1
    return "\n".join(parts)


STYLE = """
@page { size: A4 portrait; margin: 7mm; }
* { box-sizing: border-box; }
body { margin: 0; font-family: Arial, "PingFang SC", "Microsoft YaHei", sans-serif; }
main {
  --accent: #000; --warning: #000; --rule: .55pt;
  column-count: var(--cols); column-gap: 3mm; column-rule: .5pt solid var(--accent);
  font-size: var(--font-pt); line-height: 1.2; color: #000; background: white;
  overflow-wrap: break-word; orphans: 2; widows: 2;
}
main[data-theme="ink-blue"] { --accent: #063c78; --warning: #990e16; }
main[data-theme="high-contrast"] { --rule: 1pt; font-weight: 600; --warning: #840000; }
h1, h2, h3, header { color: var(--accent); margin: 0; line-height: 1.13; break-after: avoid-column; page-break-after: avoid; }
h1 { column-span: all; font-size: 1.48em; border-bottom: 1.6pt solid; padding-bottom: .12em; margin-bottom: .25em; }
h2 { font-size: 1.22em; border-bottom: var(--rule) solid; margin-top: .35em; }
h3 { font-size: 1.08em; margin-top: .3em; }
p, ul, ol, table, pre, .display { margin: .22em 0; }
ul, ol { padding-left: 1.45em; }
li, tr { break-inside: avoid; page-break-inside: avoid; }
thead { display: table-header-group; }
table { width: 100%; border-collapse: collapse; table-layout: auto; font-size: .96em; font-variant-numeric: tabular-nums; }
th, td { border: .5pt solid; text-align: left; vertical-align: top; padding: .13em .24em; }
th { color: var(--accent); border-bottom: var(--rule) solid; }
code { font: .95em/1.18 ui-monospace, Menlo, Consolas, monospace; overflow-wrap: break-word; }
pre, .display { white-space: pre-wrap; tab-size: 4; }
pre { border-left: 1pt solid var(--accent); padding-left: .55em; font: .92em/1.16 ui-monospace, Menlo, Consolas, monospace; }
.math { font-family: "STIX Two Math", "Cambria Math", math, "Times New Roman", serif; font-size: 1.04em; overflow-wrap: break-word; font-variant-numeric: tabular-nums; }
.math math { font-family: "STIX Two Math", "Cambria Math", math, "Times New Roman", serif; max-width: 100%; }
.math mi.op { padding-inline-end: .16em; }
.math mfrac > :first-child { padding-bottom: .12em; }
.math mfrac > :last-child { padding-top: .08em; }
.math mfrac msub > :last-child, .math mfrac msup > :last-child { font-size: max(4.8pt, .82em); }
.math mover > mo { font-weight: 600; }
.math sup, .math sub { font-size: .72em; line-height: 0; vertical-align: baseline; position: relative; }
.math sup { top: -.38em; }
.math sub { bottom: -.2em; margin-right: .06em; }
.keep-pair, .compact-table { break-inside: avoid; page-break-inside: avoid; -webkit-column-break-inside: avoid; }
.display { text-align: center; break-inside: avoid; page-break-inside: avoid; }
.card { border: var(--rule) solid var(--accent); margin: .34em 0; padding: .26em .4em; break-inside: avoid; page-break-inside: avoid; -webkit-column-break-inside: avoid; }
.card > :last-child { margin-bottom: 0; }
header { font-weight: bold; }
header b { border-right: var(--rule) solid; padding-right: .35em; margin-right: .2em; }
.formula header { background: #eaeaea; margin: -.26em -.4em .22em; padding: .16em .4em; border-bottom: var(--rule) solid var(--accent); }
.route { border-top: 1.6pt solid var(--accent); }
.route header { background: var(--accent); color: #fff; margin: -.26em -.4em .22em; padding: .16em .4em; }
.route header b { border-right-color: rgba(255,255,255,.8); }
.trap { border-color: var(--warning); border-left: 2.5pt solid var(--warning); }
.trap header { color: var(--warning); }
.trap header::before { content: "!"; display: inline-block; background: var(--warning); color: #fff; padding: 0 .28em; margin-right: .28em; font-weight: 900; }
.dg-fork, .dg-flow, .dg-exchange {
  margin: .25em 0; color: #000; font-size: max(5.2pt, 1em); overflow-wrap: anywhere;
  break-inside: avoid; page-break-inside: avoid; -webkit-column-break-inside: avoid;
}
:is(.dg-fork, .dg-flow, .dg-exchange) :is(code, .math) {
  font-size: max(5.2pt, 1em); overflow-wrap: anywhere;
}
:is(.dg-fork, .dg-flow, .dg-exchange) .math :is(sup, sub) { font-size: max(5.2pt, .72em); }
.dg-fork, .dg-exchange { border: var(--rule) solid #222; }
.dg-fork > div, .dg-exchange > div {
  display: grid; align-items: center; gap: .3em; padding: .1em .3em;
}
.dg-fork > div:first-child, .dg-exchange > div:first-child { border-bottom: var(--rule) solid #222; }
.dg-fork > div + div { grid-template-columns: 1fr auto 2fr; }
.dg-flow { display: flex; flex-wrap: wrap; align-items: center; gap: .2em; }
.dg-flow > div { display: flex; align-items: center; gap: .2em; max-width: 100%; }
.dg-flow > div > span { border: var(--rule) solid #222; padding: .1em .25em; }
.dg-exchange { background: #fff; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
.dg-exchange > div:first-child { grid-template-columns: 1fr 1fr; background: #f2f2f2; }
.dg-exchange > div:first-child > :last-child { text-align: right; }
.dg-exchange > div + div {
  grid-template-columns: 1.15em 1fr 1.15em; gap: 0; text-align: center;
  padding: .12em .35em .18em; position: relative;
  background:
    linear-gradient(#777, #777) .92em 0 / .6pt 100% no-repeat,
    linear-gradient(#777, #777) calc(100% - .92em) 0 / .6pt 100% no-repeat;
}
.dg-exchange > div + div::before {
  content: ""; position: absolute; left: 1.05em; right: 1.05em; bottom: .34em;
  border-bottom: .8pt solid #111; z-index: 0;
}
.dg-exchange > div + div > span {
  position: relative; z-index: 1; padding: 0 .25em .28em; line-height: 1.15;
}
.dg-exchange > div + div > b {
  position: relative; z-index: 1; align-self: end; line-height: .95; font-weight: 900;
}
@media screen {
  body { background: #e5ebf0; }
  .toolbar {
    position: sticky; top: 0; z-index: 2; background: #112538; color: white;
    display: flex; align-items: center; justify-content: center; gap: .75em;
    padding: .75em; flex-wrap: wrap; font: 14px/1.4 system-ui, sans-serif;
  }
  select, input, button { font: inherit; border: none; padding: .28em .44em; border-radius: 4px; }
  input { width: 4.8em; }
  button { background: #84f1d2; cursor: pointer; color: #102439; font-weight: bold; }
  output { color: #84f1d2; font-variant-numeric: tabular-nums; }
  output.over { color: #ffb597; }
  .paper { width: 210mm; min-height: 297mm; margin: 5mm auto; padding: 7mm;
           background: white; box-shadow: 0 2px 16px #11253825; position: relative; }
  .paper main {
    background-image: repeating-linear-gradient(
      to bottom,
      transparent 0,
      transparent calc(283mm - 1px),
      rgba(217, 56, 30, .72) calc(283mm - 1px),
      rgba(217, 56, 30, .72) 283mm
    );
  }
}
@media print {
  .toolbar { display: none; }
  .paper { padding: 0; margin: 0; width: auto; min-height: auto; box-shadow: none; }
  main { print-color-adjust: exact; -webkit-print-color-adjust: exact; background-image: none; }
}
"""

MATH_STYLE = """
math {
  font-family: "Cambria Math", "STIX Two Math", math, serif;
  font-size: max(6pt, 1.04em); line-height: normal; color: inherit;
  max-inline-size: 100%; overflow: visible; break-inside: avoid;
}
math[display="block"] { margin-block: .28em; }
math :is(mfrac, msqrt, mroot, msubsup, munderover) { padding-inline: .04em; }
math :is(msub, msup, msubsup, munder, mover, munderover, mroot) > :not(:first-child),
math[display="inline"] mfrac > *, math mfrac mfrac > * { font-size: max(5.2pt, .76em); }
main[data-theme="bw-print"] math { font-weight: 400; }
main[data-theme="ink-blue"] math { color: var(--accent); }
main[data-theme="high-contrast"] math { font-weight: 600; }
main .route > header math { color: inherit; }
@media print {
  main[data-theme] math { color: #000; }
  main[data-theme] .route > header math { color: inherit; }
}
"""

SCRIPT_START = """
const sheet = document.querySelector('main');
const cols = document.getElementById('cols');
const pagesSel = document.getElementById('pages');
const font = document.getElementById('font');
const theme = document.getElementById('theme');
const usage = document.getElementById('usage');
function measure() {"""

# Native MathML rows do not wrap in Chrome. Fit only rows wider than their
# available box, recalculating after the user changes columns or font size.
MATH_FIT = """
  const formulas = sheet.querySelectorAll('math');
  for (const formula of formulas) formula.style.zoom = '';
  for (const formula of formulas) {
    const width = formula.getBoundingClientRect().width;
    const content = formula.firstElementChild.getBoundingClientRect().width;
    if (content > width + 1) formula.style.zoom = String(width / content);
  }"""

SCRIPT_END = """
  const pagePx = 283 * 96 / 25.4;
  const targetPages = Number(pagesSel ? pagesSel.value : sheet.dataset.pages);
  sheet.dataset.pages = String(targetPages);
  const h = sheet.getBoundingClientRect().height;
  const ratio = h / (pagePx * targetPages);
  const overMm = Math.max(0, Math.round((h - pagePx * targetPages) * 25.4 / 96));
  usage.classList.toggle('over', ratio > 1);
  usage.textContent = '目标 ' + targetPages + ' 页 · 估占 ' + (ratio * 100).toFixed(1) + '%'
    + (ratio > 1 ? '（超页约 ' + overMm + 'mm）' : '') + (font.valueAsNumber < 5.2 ? ' · 小字警告' : '');
}
document.querySelector('.toolbar').addEventListener('input', () => {
  if (!(font.valueAsNumber > 0)) return;
  sheet.style.setProperty('--cols', cols.value);
  sheet.style.setProperty('--font-pt', font.valueAsNumber + 'pt');
  sheet.dataset.theme = theme.value;
  measure();
});
document.getElementById('print').addEventListener('click', () => window.print());
document.fonts.ready.then(measure);
measure();
"""


def render_html(blocks, cols=3, pages=1, font_pt=6.5, theme="bw-print", math_mode="off", unsupported_math=None):
    title = next((b.text for b in blocks if b.kind == "h1"), "A4 CheatSheet")
    columns = "".join(f'<option{" selected" if c == cols else ""}>{c}</option>' for c in (2, 3, 4))
    page_opts = "".join(f'<option{" selected" if p == pages else ""}>{p}</option>' for p in (1, 2, 4))
    themes = "".join(f'<option{" selected" if t == theme else ""}>{t}</option>' for t in THEMES)
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<style>{STYLE}{MATH_STYLE if math_mode == "on" else ""}</style>
</head>
<body>
<div class="toolbar">
<strong>A4 / 速查排版</strong>
<label>栏数 <select id="cols">{columns}</select></label>
<label>页数 <select id="pages">{page_opts}</select></label>
<label>字号 (pt) <input id="font" type="number" min="0.1" step="0.1" value="{font_pt}"></label>
<label>主题 <select id="theme">{themes}</select></label>
<output id="usage" aria-live="polite"></output>
<button id="print" type="button">打印 / 导出 PDF</button>
</div>
<div class="paper">
<main data-theme="{escape(theme)}" data-pages="{pages}" style="--cols: {cols}; --font-pt: {font_pt}pt">
{render_blocks(blocks, math_mode, unsupported_math)}
</main>
</div>
<script>{SCRIPT_START}{MATH_FIT if math_mode == "on" else ""}{SCRIPT_END}</script>
</body>
</html>
"""
