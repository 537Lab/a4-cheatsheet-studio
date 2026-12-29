"""v2.2.0: local scaling, compact inline limits, denser columns, 0.05pt steps and import auto-fit."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

from measure_layout import _run_chrome_dom_probe, resolve_chrome

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "studio.html").read_text(encoding="utf-8")
SCRIPT = HTML.split("<script>", 1)[1].split("</script>", 1)[0]
PARSER = SCRIPT.split('const source = document.getElementById("source");')[0]
MEGA = ROOT.parent / "a4-viral-launch" / "out_a4_v6_purevisual" / "DEDUP_MEGA.md"

try:
    CHROME = resolve_chrome()
except FileNotFoundError:
    CHROME = None


@unittest.skipUnless(shutil.which("node"), "node is required")
class MathTests(unittest.TestCase):
    def render(self, *sources: str) -> list:
        code = PARSER + f"\nconsole.log(JSON.stringify({json.dumps(sources, ensure_ascii=False)}.map(s => markdown(s))));"
        proc = subprocess.run([shutil.which("node"), "-"], input=code, capture_output=True, text=True, check=True)
        return json.loads(proc.stdout)

    def test_limits_are_beside_inline_operators_and_stacked_in_blocks(self):
        for tex, inline_tag, block_tag in (
            (r"\sum_{i=1}^n x", "msubsup", "munderover"), (r"\int_a^b x", "msubsup", "munderover"),
            (r"\prod_i x", "msub", "munder"), (r"\lim_{n} x", "msub", "munder"), (r"\sum^n x", "msup", "mover"),
        ):
            with self.subTest(tex=tex):
                inline, block = self.render(f"设 ${tex}$", f"$${tex}$$")
                self.assertIn(f"<{inline_tag}>", inline)
                self.assertNotRegex(inline, r"<m(under|over)")
                self.assertIn(f"<{block_tag}>", block)

    def test_inline_braces_stay_stacked(self):
        html, = self.render(r"设 $\underbrace{a}_{n}+\overbrace{b}^{m}$")
        self.assertEqual((html.count("<munder>"), html.count("<mover>")), (2, 2))

    def test_function_names_are_spaced_only_from_operands(self):
        thin = '<mspace width=".167em"/>'
        log = '<mi mathvariant="normal">log</mi>'
        both, call, relation, script = self.render(r"$n\log n$", r"$\log(n)$", r"$a=\log x$", r"$2\log_2 n$")
        self.assertIn("<mi>n</mi>" + thin + log + thin + "<mi>n</mi>", both)
        self.assertNotIn(thin, call)
        self.assertEqual(relation.count(thin), 1)
        self.assertIn("</msub>" + thin, script)

    def test_greek_variants(self):
        html, bold = self.render(r"$\epsilon\varepsilon\phi\varphi$", r"$\bm{\epsilon}\bm{\varepsilon}\bm{\phi}\bm{\varphi}$")
        self.assertEqual(re.findall(r"<mi>(.)</mi>", html), list("ϵεϕφ"))
        self.assertEqual(re.findall(r'<mi mathvariant="normal">(.)</mi>', bold),
                         ["\U0001D6DC", "\U0001D6C6", "\U0001D6DF", "\U0001D6D7"])


@unittest.skipUnless(CHROME, "No Chromium-based browser installed")
class BrowserTests(unittest.TestCase):
    def probe(self, body: str) -> dict:
        script = """
const pick = (group, value) => document.querySelector(`#${group} button[value="${value}"]`).click();
const choose = (id, value) => { const el = document.getElementById(id); el.value = value; el.onchange(); };
const load = text => { source.value = text; render(); };
const fitOf = el => Number(getComputedStyle(el).getPropertyValue("--fit"));
// Lowest text in each column as a share of the page height. Text only: a box may stretch to the column end.
function columnFill() {
  const {sheet, area} = faces[0], cols = Number(currentCols()), box = area.getBoundingClientRect();
  const fill = Array(cols).fill(0), walker = document.createTreeWalker(sheet, NodeFilter.SHOW_TEXT);
  const range = document.createRange();
  while (walker.nextNode()) {
    if (!walker.currentNode.data.trim() || walker.currentNode.parentElement.closest("h1")) continue;
    range.selectNodeContents(walker.currentNode);
    for (const r of range.getClientRects()) {
      const col = Math.min(cols - 1, Math.max(0, Math.floor((r.left + r.width / 2 - box.left) / box.width * cols)));
      fill[col] = Math.max(fill[col], (r.bottom - box.top) / box.height);
    }
  }
  return fill;
}
(async () => { %s })().catch(error => ({error: String(error.stack || error)})).then(result => {
  const out = document.createElement("pre");
  out.id = "__measure_metrics__";
  out.textContent = JSON.stringify(result);
  document.body.appendChild(out);
});""" % body
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "studio.html"
            path.write_text(HTML.replace("</body>", "<script>" + script + "</script></body>"), encoding="utf-8")
            res = _run_chrome_dom_probe(CHROME, path, 90)
        self.assertNotIn("error", res)
        return res

    def test_only_wide_elements_shrink_and_errors_name_them(self):
        res = self.probe(r"""
pick("columns", "4"); font.value = 8; font.oninput();
const {sheet} = faces[0], size = el => parseFloat(getComputedStyle(el).fontSize);
load("短 $x$");
const plain = size(sheet.querySelector("math"));
// Grow each case until it is just too wide for the column, then check that it was shrunk to fit.
function grow(make, selector) {
  for (let n = 2; n < 80; n++) {
    load(make(n));
    const fit = fitOf(sheet.querySelector(selector));
    if (fit < 1) return {fit, disabled: printButton.disabled};
  }
}
const terms = n => Array(n).fill("x").join("+");
const inline = grow(n => `长 $${terms(n)}$`, "math");
const block = grow(n => `$$${terms(n)}$$`, "math");
const table = grow(n => `| 甲 | 乙 |\n| --- | --- |\n| ${"W".repeat(n)} | ${"W".repeat(n)} |`, "table");
load("短 $x$\n\n长 $" + terms(60) + "$");
const pair = [...sheet.querySelectorAll("math")].map(fitOf);
const message = usage.textContent;
load("短 $x$");
return {plain, inline, block, table, pair, message, after: size(sheet.querySelector("math")), ok: !printButton.disabled};""")
        for key, floor in (("inline", .72), ("block", .72), ("table", .8)):
            with self.subTest(kind=key):
                self.assertGreaterEqual(res[key]["fit"], floor)
                self.assertLess(res[key]["fit"], 1)
                self.assertFalse(res[key]["disabled"])
        self.assertEqual(res["pair"], [1, .72])
        self.assertRegex(res["message"], "公式「x\\+x.*…」超出栏宽")
        self.assertEqual(res["after"], res["plain"])
        self.assertTrue(res["ok"])

    def test_long_word_in_a_table_breaks_only_as_a_last_resort(self):
        res = self.probe(r"""
pick("columns", "4");
const {sheet} = faces[0], wrap = () => getComputedStyle(sheet.querySelector("td")).overflowWrap;
load("| 词 | 义 |\n| --- | --- |\n| gradient | 梯度 |");
const normal = wrap();
load("| 词 | 义 |\n| --- | --- |\n| " + "abcdefghij".repeat(12) + " | 长词 |");
return {normal, long: wrap(), disabled: printButton.disabled};""")
        self.assertEqual(res, {"normal": "break-word", "long": "anywhere", "disabled": False})

    def test_dense_styles_win_in_the_color_theme(self):
        res = self.probe(r"""
choose("theme", "color"); choose("leading", "dense");
load("## 章\n- 项\n\n易错：别漏条件\n\n| a |\n| --- |\n| b |\n\n$$x$$");
const css = s => getComputedStyle(faces[0].sheet.querySelector(s));
const h2 = css("h2"), em = parseFloat(h2.fontSize);
return {pad: parseFloat(h2.paddingTop) / em, line: parseFloat(h2.lineHeight) / em, li: css("li").breakInside,
  tr: css("tr").breakInside, display: css(".display").breakInside,
  header: css(".trap header").display, text: css(".trap p").display};""")
        self.assertAlmostEqual(res["pad"], .05, delta=.01)
        self.assertAlmostEqual(res["line"], 1.1, delta=.02)
        self.assertEqual((res["li"], res["tr"], res["display"]), ("auto", "avoid", "avoid"))
        self.assertEqual((res["header"], res["text"]), ("inline", "inline"))

    def test_import_fits_automatically(self):
        res = self.probe(r"""
const before = font.value;
await source.ondrop({preventDefault() {}, dataTransfer: {files: [new File(["# 稿\n" + "一段用来撑满页面的正文内容。\n\n".repeat(260)], "a.md")]}});
return {before, after: font.value, size: document.getElementById("size").textContent, disabled: printButton.disabled};""")
        self.assertLess(float(res["after"]), float(res["before"]))
        self.assertAlmostEqual(float(res["after"]) * 20, round(float(res["after"]) * 20), places=6)
        self.assertEqual(res["size"], f"{float(res['after']):.2f} pt")
        self.assertFalse(res["disabled"])

    def test_prompt_target_and_spare_capacity(self):
        res = self.probe(r"""
const normal = buildAIPrompt();
choose("leading", "dense");
const dense = buildAIPrompt();
pick("pages", "2");
return {normal, dense, both: buildAIPrompt(), tip: (pick("pages", "1"), load("正文内容。".repeat(100)), densityNote.textContent)};""")
        self.assertIn("1 页（单面，约 2500 字）", res["normal"])
        self.assertIn("12,000–18,000 字（保留公式、推导条件与关键表格，不要主动压缩删减）", res["dense"])
        self.assertNotIn("删除重复举例", res["dense"])
        self.assertIn("24,000–36,000 字", res["both"])
        self.assertRegex(res["tip"], r"按 4\.5pt 还能再贴约 ([\d,]+|[\d.]+ 万) ?字符")

    @unittest.skipUnless(MEGA.is_file(), "DEDUP_MEGA.md is not on this machine")
    def test_mega_sheet_fills_four_dense_columns(self):
        text = json.dumps(MEGA.read_text(encoding="utf-8"), ensure_ascii=False).replace("</", "<\\/")
        res = self.probe("load(" + text + r""");
pick("orient", "portrait"); pick("pages", "1"); applyDensity("dense");
return {cols: currentCols(), font: font.value, fill: columnFill(), usage: usage.textContent,
        overflow: overflow(), disabled: printButton.disabled};""")
        print("\nmega:", res)
        self.assertEqual(res["cols"], "4")
        self.assertEqual(res["overflow"], "")
        self.assertFalse(res["disabled"])
        self.assertGreaterEqual(max(res["fill"]), .96)
        self.assertLessEqual(max(res["fill"]), 1.001)
        self.assertGreaterEqual(min(res["fill"]), .88)


if __name__ == "__main__":
    unittest.main()
