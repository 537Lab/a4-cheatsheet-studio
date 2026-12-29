"""v2.0.0: orientation, 5 columns, themes, ==highlight==, compact spacing and saved state."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

from measure_layout import _run_chrome_dom_probe, _run_chrome_pdf, resolve_chrome

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "studio.html").read_text(encoding="utf-8")
SCRIPT = HTML.split("<script>", 1)[1].split("</script>", 1)[0]
PARSER = SCRIPT.split('const source = document.getElementById("source");')[0]

try:
    CHROME = resolve_chrome()
except FileNotFoundError:
    CHROME = None


def run_node(code: str):
    proc = subprocess.run([shutil.which("node"), "-"], input=code, capture_output=True, text=True, check=True)
    return json.loads(proc.stdout)


@unittest.skipUnless(shutil.which("node"), "node is required")
class HighlightTests(unittest.TestCase):
    def convert(self, fn: str, cases: list) -> list:
        return run_node(PARSER + f"\nconsole.log(JSON.stringify({json.dumps(cases, ensure_ascii=False)}.map(s => {fn}(s))));")

    def test_highlight_renders_everywhere_inline_does(self):
        mark = '<mark class="hl">{}</mark>'.format
        plain, two, bold, outer, code_in, xss, math = self.convert("inline", [
            "先看==重点==。", "==甲== 与 ==乙==", "==**粗**重点==", "**==重点==**", "==`a==b`==",
            "==<img src=x>==", r"==$P(B)>0$ 时==",
        ])
        self.assertEqual(plain, "先看" + mark("重点") + "。")
        self.assertEqual(two, mark("甲") + " 与 " + mark("乙"))
        self.assertEqual(bold, mark("<strong>粗</strong>重点"))
        self.assertEqual(outer, "<strong>" + mark("重点") + "</strong>")
        self.assertEqual(code_in, mark("<code>a==b</code>"))
        self.assertEqual(xss, mark("&lt;img src=x&gt;"))
        self.assertRegex(math, r'^<mark class="hl"><math .*</math> 时</mark>$')
        table, heading, item = self.convert("markdown", [
            "| 甲 | 乙 |\n| --- | --- |\n| ==一==<br>二 | 三 |", "## ==必考==", "- ==结论==",
        ])
        self.assertIn("<td>" + mark("一") + "<br>二</td>", table)
        self.assertEqual(heading, "<h2>" + mark("必考") + "</h2>")
        self.assertIn("<li>" + mark("结论") + "</li>", item)

    def test_comparisons_and_page_breaks_are_not_highlights(self):
        cases = ["a==b && c==d", "a == b 且 c == d", "x[0]==1, x[1]==2", "a===b, c===d", "====", "== 空格 ==", "未闭合 ==重点", "`==x==`"]
        for case, html in zip(cases, self.convert("inline", cases)):
            with self.subTest(case=case):
                self.assertNotIn("<mark", html)
        self.assertEqual(self.convert("markdown", ["==="]), ['<hr class="pagebreak">'])

    def test_normalize_unwraps_highlighted_display_formula(self):
        self.assertEqual(
            self.convert("normalizeAI", ["结论：==$$x^2$$==", "==关键结论==", "a==b"]),
            ["结论：\n$$x^2$$", "==关键结论==", "a==b"])

    def test_default_example_shows_highlights(self):
        marks, raw = run_node(PARSER + "\nconst h = markdown(drafts[0]);"
                              'console.log(JSON.stringify([h.split("<mark").length - 1, h.includes("==")]));')
        self.assertEqual(marks, 5)
        self.assertFalse(raw)


@unittest.skipUnless(shutil.which("node"), "node is required")
class SavedStateTests(unittest.TestCase):
    STUBS = r"""
const classList = () => { const on = new Set(); return {on, contains: c => on.has(c), toggle: (c, v) => v ? on.add(c) : on.delete(c)}; };
const buttons = (values, pressed) => values.map(value => {
  const attrs = {"aria-pressed": String(value === pressed)};
  return {value, setAttribute: (k, v) => { attrs[k] = String(v); }, getAttribute: k => attrs[k]};
});
const style = {setProperty(k, v) { this[k] = v; }};
const frame = {classList: classList(), style};
const source = {value: ""}, fit = {}, pageStyle = {};
const pad = {value: "7"}, font = {value: "8.5", min: "3.0", max: "9.5"}, theme = {value: "color"}, leading = {value: "normal"};
frame.classList.on.add("theme-color");
const columns = buttons(["2", "3", "4", "5", "6"], "3"), orients = buttons(["portrait", "landscape"], "portrait");
const pageButtons = buttons(["1", "2"], "1"), themeChips = buttons(["color", "bw", "hand"], "color");
let stored = SAVED;
const localStorage = {getItem: () => stored, setItem: (_, v) => { stored = v; }};
"""

    def restore(self, saved) -> dict:
        state = SCRIPT[SCRIPT.index("const STORAGE_KEY"):SCRIPT.index("function activeFaces()")]
        value = "null" if saved is None else json.dumps(json.dumps(saved, ensure_ascii=False), ensure_ascii=False)
        return run_node(PARSER + self.STUBS.replace("SAVED", value) + state + """
const kept = loadState();
const page = pageStyle.textContent;
saveState();
console.log(JSON.stringify({kept, page, classes: [...frame.classList.on], cols: style["--cols"], out: JSON.parse(stored), drafts,
  chips: themeChips.filter(b => b.getAttribute("aria-pressed") === "true").map(b => b.value)}));
""")

    def test_new_settings_round_trip(self):
        saved = {"text": "# 我的", "orient": "landscape", "cols": "5", "pages": "2",
                 "pad": "4", "leading": "compact", "font": "7.5", "theme": "hand",
                 "recent": [{"text": "# 上一份", "layout": {"leading": "dense", "pad": "2", "cols": "4", "pages": "1"}}]}
        res = self.restore(saved)
        self.assertEqual({k: res["out"][k] for k in saved}, saved)
        self.assertTrue(res["kept"])
        self.assertEqual(res["chips"], ["hand"])
        self.assertEqual(sorted(res["classes"]), ["compact", "duplex", "landscape", "theme-hand"])
        self.assertEqual(res["cols"], "5")
        self.assertEqual(res["page"], "@page { size: A4 landscape; margin: 0; }")

    def test_v1_state_migrates(self):
        for bw, theme, classes in ((True, "bw", ["bw"]), (False, "color", ["theme-color"])):
            with self.subTest(bw=bw):
                res = self.restore({"active": 0, "text": "# 旧稿", "cols": "4", "pages": "1", "pad": "7", "font": "8", "bw": bw})
                self.assertEqual(res["out"]["theme"], theme)
                self.assertEqual(res["classes"], classes)
                self.assertEqual(res["out"]["text"], "# 旧稿")
                self.assertEqual((res["out"]["cols"], res["out"]["orient"], res["out"]["leading"]), ("4", "portrait", "normal"))

    def test_untouched_old_examples_are_replaced_but_edits_stay(self):
        v2 = run_node((ROOT / "tests" / "fixtures" / "v220_examples.js").read_text(encoding="utf-8")
                      + "\nconsole.log(JSON.stringify(drafts));")
        v1 = [text.replace("==", "") for text in v2]  # The same examples before highlights existed.
        for old in (v1, v2):
            for active, slot in ((0, 0), (1, 2), (2, 3)):
                res = self.restore({"active": active, "drafts": old, "text": old[active]})
                self.assertEqual((res["kept"], res["out"]["text"]), (False, res["drafts"][slot]))
                self.assertEqual(res["out"]["recent"], [])
            edited = old[1] + "\n- 我的补充"
            res = self.restore({"active": 1, "drafts": [old[0], edited, old[2]], "text": edited})
            self.assertEqual((res["kept"], res["out"]["text"], res["out"]["recent"]), (True, edited, []))

    def test_edits_in_other_v230_examples_become_earlier_notes(self):
        drafts = self.restore(None)["drafts"]
        layout = {"leading": "dense", "pad": "2", "cols": "4", "pages": "1"}
        res = self.restore({"active": 0, "text": "# 正在写", "drafts": ["# 正在写", drafts[1], "# 网络改稿", drafts[3]],
                            "layouts": [None, None, layout]})
        self.assertEqual(res["out"]["text"], "# 正在写")
        self.assertEqual(res["out"]["recent"], [{"text": "# 网络改稿", "layout": layout}])

    def test_invalid_values_keep_defaults(self):
        res = self.restore({"orient": "x", "cols": "9", "leading": "x", "theme": "x"})
        self.assertEqual(res["classes"], ["theme-color"])
        self.assertEqual(res["out"]["cols"], "3")


class MarkupTests(unittest.TestCase):
    def test_controls_and_print_rules(self):
        for token in (
            '<style id="page-orientation">@page { size: A4 portrait; margin: 0; }</style>',
            '<option value="color">彩色分章</option><option value="classic">经典学院蓝</option>'
            '<option value="bw">黑白极锐</option><option value="hand">手写底稿</option>',
            '<option value="normal">标准</option><option value="compact">紧凑</option>',
            'id="frame" class="theme-color"', "手写底稿视图：适合照着分栏比例抄写", "`==关键结论==`",
        ):
            self.assertIn(token, HTML)
        self.assertEqual(len(re.findall(r"@page \{", HTML.split("<script>")[0])), 1)
        rules = HTML.split("@media print")[1].split("</style>")[0]
        self.assertIn(".duplex #paper, .duplex #paper-back { height: 296.8mm; }", rules)
        self.assertIn(".landscape #paper, .landscape #paper-back { height: 209.8mm; }", rules)
        # Equal specificity: the landscape height must come last to win on both sides.
        self.assertLess(rules.index("296.8mm"), rules.index("209.8mm"))
        for name in ("orient", "columns", "pages", "pad", "font", "size", "fit", "print", "source", "rescue",
                     "paper", "paper-back", "copy-ai-prompt", "paste-ai", "theme", "leading"):
            self.assertEqual(HTML.count(f'id="{name}"'), 1, name)

    def test_chapter_palette_contrast(self):
        def luminance(color):
            rgb = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            linear = [c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4 for c in rgb]
            return sum(a * b for a, b in zip((.2126, .7152, .0722), linear))

        def contrast(a, b):
            hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
            return (hi + .05) / (lo + .05)

        rows = re.findall(r"\.theme-color \.(?:sheet|ch\d) \{ --ink: (#\w{6}); --accent: (#\w{6}); --tint: (#\w{6});", HTML)
        self.assertEqual(len(rows), 8)
        for ink, accent, tint in rows:
            with self.subTest(ink=ink):
                self.assertGreaterEqual(contrast(ink, tint), 7)
                self.assertGreaterEqual(contrast(accent, tint), 4.5)
                self.assertGreaterEqual(contrast("#ffffff", accent), 4.5)


@unittest.skipUnless(CHROME, "No Chromium-based browser installed")
class BrowserTests(unittest.TestCase):
    CASES = [(orient, cols, pages, theme)
             for orient in ("portrait", "landscape") for pages in ("1", "2")
             for cols, theme in (("3", "color"), ("5", "hand"))]

    def page(self, folder: str, script: str) -> Path:
        path = Path(folder) / "studio.html"
        path.write_text(HTML.replace("</body>", "<script>" + script + "</script></body>"), encoding="utf-8")
        return path

    def probe(self, script: str) -> dict:
        with tempfile.TemporaryDirectory() as folder:
            path = self.page(folder, """
const pick = (group, value) => document.querySelector(`#${group} button[value="${value}"]`).click();
const choose = (id, value) => { const el = document.getElementById(id); el.value = value; el.onchange(); };
const result = (() => {""" + script + """})();
const out = document.createElement("pre");
out.id = "__measure_metrics__";
out.textContent = JSON.stringify(result);
document.body.appendChild(out);""")
            return _run_chrome_dom_probe(CHROME, path, 60)

    def test_pdf_page_count_and_orientation(self):
        for orient, cols, pages, theme in self.CASES:
            with self.subTest(orient=orient, cols=cols, pages=pages, theme=theme), tempfile.TemporaryDirectory() as folder:
                path = self.page(folder, f"""
document.querySelector('#orient [value="{orient}"]').click();
document.querySelector('#columns [value="{cols}"]').click();
document.querySelector('#pages [value="{pages}"]').click();
theme.value = "{theme}"; theme.onchange(); autoFit();""")
                pdf = Path(folder) / "out.pdf"
                self.assertEqual(_run_chrome_pdf(CHROME, path, pdf, 60), int(pages))
                boxes = re.findall(rb"/MediaBox\s*\[\s*0 0 ([\d.]+) ([\d.]+)", pdf.read_bytes())
                self.assertTrue(boxes)
                for width, height in boxes:
                    self.assertEqual(float(width) > float(height), orient == "landscape")

    def test_examples_fit_and_compact_saves_space(self):
        res = self.probe("""
const used = () => faces[0].sheet.scrollHeight / faces[0].area.clientHeight;
const rows = [];
for (const orient of ["portrait", "landscape"]) for (const cols of ["2", "3", "4", "5"]) for (const t of [0, 2, 3]) {
  examples[t].click(); pick("orient", orient); pick("columns", cols); fit.click();
  rows.push([orient, cols, t, font.value, usage.textContent, printButton.disabled]);
}
pick("orient", "portrait"); examples[0].click();
const defaultOk = !printButton.disabled;
examples[3].click(); // Mostly text, where line spacing matters.
const normal = used();
choose("leading", "compact");
return {rows, defaultOk, normal, compact: used()};""")
        print("\nfit:", *res["rows"], f"normal {res['normal']:.3f} compact {res['compact']:.3f}", sep="\n  ")
        self.assertTrue(res["defaultOk"])
        self.assertLess(res["compact"], res["normal"] * .93)
        for row in res["rows"]:
            # Narrow portrait columns may still be too tight for long formulas; the rescue bar covers that.
            if (row[0], row[1]) != ("portrait", "5"):
                self.assertFalse(row[5], row)

    def test_chapter_colors_continue_on_the_back(self):
        res = self.probe("""
source.value = [1, 2, 3, 4, 5, 6, 7, 8, 9].map(n => `## 章${n}\\n内容`).join("\\n").replace("## 章4", "===\\n## 章4");
render(); pick("pages", "2");
return {h2: faces.map(f => [...f.sheet.querySelectorAll("h2")].map(h => h.className)),
        ink: [...document.querySelectorAll(".sheet h2")].map(h => getComputedStyle(h).color)};""")
        self.assertEqual(res["h2"], [["ch1", "ch2", "ch3"], ["ch4", "ch5", "ch6", "ch7", "ch8", "ch1"]])
        self.assertEqual(len(set(res["ink"])), 8)

    def test_rescue_bar_recomputes_in_landscape(self):
        res = self.probe("""
source.value = "## 长章\\n" + "这一段用来撑满页面。\\n".repeat(700) + "## 短章\\n内容";
render(); pick("orient", "landscape"); pick("columns", "5");
const before = rescueBar.textContent;
[...rescueBar.querySelectorAll("button")].find(b => b.textContent === "改用紧凑行距").click();
return {before, after: rescueBar.textContent, leading: leading.value, disabled: printButton.disabled};""")
        self.assertRegex(res["before"], r"放不下（约超出 \d+%）.*长章 \d+%")
        self.assertEqual(res["leading"], "compact")
        self.assertNotIn("改用紧凑行距", res["after"])


if __name__ == "__main__":
    unittest.main()
