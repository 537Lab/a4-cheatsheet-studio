"""v2.3.0: full-page examples, a reversible 高密排版 switch, and old saves moving to the new examples."""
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
OLD_EXAMPLES = (ROOT / "tests" / "fixtures" / "v220_examples.js").read_text(encoding="utf-8")

try:
    CHROME = resolve_chrome()
except FileNotFoundError:
    CHROME = None


def run_node(code: str):
    proc = subprocess.run([shutil.which("node"), "-"], input=code, capture_output=True, text=True, check=True)
    return json.loads(proc.stdout)


class MarkupTests(unittest.TestCase):
    def test_wording_and_palette(self):
        self.assertNotIn("极密神纸", HTML)
        self.assertRegex(HTML, r'<button id="preset-dense" type="button" aria-pressed="false" title="[^"]*再次点击可恢复">极限高密</button>')
        for color in ("#fbf9f5", "#e5dfd3", "#e6e1d6", "#1a1d21", "#6e685f", "#1b634b", "#144e3b", "#b5432e"):
            self.assertIn(color, HTML)
        self.assertNotIn("#00776e", HTML)

    def test_desk_color_and_shadow_are_for_the_screen_only(self):
        everywhere, rest = HTML.split("@media screen {")
        self.assertNotIn("var(--desk)", everywhere)
        self.assertIn("var(--desk)", rest)
        self.assertNotRegex(everywhere, r"#paper[^{]*\{[^}]*box-shadow")
        self.assertNotRegex(rest.split("@media print")[1].split("</style>")[0], r"box-shadow|--desk|--paper\)")


@unittest.skipUnless(shutil.which("node"), "node is required")
class ExampleTests(unittest.TestCase):
    def test_every_formula_and_diagram_in_the_examples_parses(self):
        for index, (size, raw, marks) in enumerate(run_node(PARSER + """
console.log(JSON.stringify(drafts.map(d => {
  const html = markdown(d);
  return [d.length, html.match(/<(?:code|pre) class="raw">.*/g) || [], html.includes("==")];
})));""")):
            with self.subTest(example=index):
                self.assertEqual(raw, [])
                self.assertFalse(marks)
                self.assertGreater(size, 23000 if index == 1 else 2500)


@unittest.skipUnless(CHROME, "No Chromium-based browser installed")
class BrowserTests(unittest.TestCase):
    HELPERS = """
const pick = (group, value) => document.querySelector(`#${group} button[value="${value}"]`).click();
const choose = (id, value) => { const el = document.getElementById(id); el.value = value; el.onchange(); };
const look = () => ({leading: leading.value, pad: pad.value, cols: currentCols(), font: font.value,
  pressed: presetDense.getAttribute("aria-pressed")});
const presetDense = document.getElementById("preset-dense");
const page = () => ({font: Number(font.value), used: faces[0].sheet.scrollHeight / faces[0].area.clientHeight,
  rawCount: document.querySelectorAll(".sheet .raw").length, message: overflow(), disabled: printButton.disabled,
  over: faces[0].paper.classList.contains("over"), pages: duplex() ? 2 : 1});
"""

    def probe(self, body: str, before: str = "") -> dict:
        script = self.HELPERS + """
const result = (() => {""" + body + """})();
const out = document.createElement("pre");
out.id = "__measure_metrics__";
out.textContent = JSON.stringify(result);
document.body.appendChild(out);"""
        html = HTML.replace("</body>", "<script>" + script + "</script></body>")
        # The file has a fresh address each time, but clear the store in case the browser shares it.
        html = html.replace("<script>", "<script>try { localStorage.clear(); } catch {}" + before + "</script><script>", 1)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "studio.html"
            path.write_text(html, encoding="utf-8")
            return _run_chrome_dom_probe(CHROME, path, 90)

    def assert_full_page(self, page: dict, expected_pages: int = 1):
        self.assertEqual((page["message"], page["disabled"], page["over"]), ("", False, False))
        self.assertEqual((page["rawCount"], page["pages"]), (0, expected_pages))
        self.assertGreaterEqual(page["used"], .94)
        self.assertLessEqual(page["used"], 1.001)

    def test_first_open_shows_a_full_readable_page(self):
        page = self.probe("return page();")
        print("\nfirst open:", page)
        self.assert_full_page(page)
        self.assertGreaterEqual(page["font"], 6.5)

    def test_every_example_fills_one_page_from_any_state(self):
        res = self.probe("""
const rows = [];
for (const index of [1, 2, 3, 0]) {
  pick("pages", "2"); choose("pad", "9");
  examples[index].click();
  rows.push([index, page(), look()]);
}
return rows;""")
        for index, page, look in res:
            with self.subTest(example=index):
                print("\nexample", index, page)
                self.assert_full_page(page, expected_pages=2 if index == 1 else 1)
                self.assertEqual(look["pressed"], "true" if index == 1 else "false")

    def test_dense_switch_restores_the_previous_layout(self):
        res = self.probe("""
const steps = {};
choose("leading", "compact"); choose("pad", "5"); pick("columns", "2"); font.value = 5.35; font.oninput();
steps.before = look();
presetDense.click(); steps.on = look(); steps.noteOn = densityNote.textContent;
presetDense.click(); steps.off = look(); steps.noteOff = densityNote.textContent;
return steps;""")
        self.assertEqual(res["before"], {"leading": "compact", "pad": "5", "cols": "2", "font": "5.35", "pressed": "false"})
        self.assertEqual({k: res["on"][k] for k in ("leading", "pad", "cols", "pressed")},
                         {"leading": "dense", "pad": "2", "cols": "4", "pressed": "true"})
        self.assertRegex(res["noteOn"], r"^极限高密（2mm 边距 · 1\.05 行距 · 4 栏） · 字号 5\.35pt → [\d.]+pt（\+\d+% 更清晰）")
        self.assertEqual(res["off"], res["before"])
        self.assertRegex(res["noteOff"], r"^自定义（5mm 边距 · 1\.18 行距 · 2 栏） · 字号 [\d.]+pt → 5\.35pt（−\d+%）")

    def test_dense_switch_follows_manual_changes(self):
        res = self.probe("""
const steps = {};
presetDense.click(); pick("columns", "3"); steps.left = look();
choose("leading", "dense"); choose("pad", "2"); pick("columns", "4"); steps.byHand = look();
presetDense.click(); steps.standard = look();
presetDense.click(); pick("orient", "landscape"); steps.turned = look();
choose("pad", "3"); steps.padded = look();
return steps;""")
        self.assertEqual(res["left"]["pressed"], "false")
        self.assertEqual(res["byHand"]["pressed"], "true")
        self.assertEqual({k: res["standard"][k] for k in ("leading", "pad", "cols", "pressed")},
                         {"leading": "normal", "pad": "7", "cols": "3", "pressed": "false"})
        self.assertEqual((res["turned"]["cols"], res["turned"]["pressed"]), ("6", "true"))
        self.assertEqual(res["padded"]["pressed"], "false")

    def test_leaving_the_dense_example_returns_to_the_standard_layout(self):
        res = self.probe("""
examples[1].click(); presetDense.click();
return {look: look(), page: page()};""")
        self.assertEqual((res["look"]["leading"], res["look"]["pad"], res["look"]["cols"]), ("normal", "7", "3"))
        self.assertEqual(res["page"]["message"], "")

    def test_edited_notes_come_back_in_their_own_layout(self):
        res = self.probe("""
source.value += "\\n- 我的补充"; render(); pick("columns", "2");
examples[1].click();
document.getElementById("examples-toggle").click();
document.querySelector("#recent button").click();
return {look: look(), mine: source.value.endsWith("我的补充")};""")
        self.assertTrue(res["mine"])
        self.assertEqual((res["look"]["leading"], res["look"]["pad"], res["look"]["cols"]), ("normal", "7", "2"))

    def test_old_saves_get_the_new_examples_and_keep_edited_notes(self):
        old = run_node(OLD_EXAMPLES + "\nconsole.log(JSON.stringify(drafts));")
        self.assertEqual(len(old), 3)
        for active, drafts in ((0, old), (1, [old[0], "# 我的网络笔记", old[2]])):
            with self.subTest(active=active):
                saved = {"active": active, "drafts": drafts, "text": drafts[active], "cols": "4", "pages": "1",
                         "pad": "2", "leading": "dense", "font": "8.5", "theme": "bw", "orient": "portrait"}
                payload = json.dumps(json.dumps(saved, ensure_ascii=False), ensure_ascii=False).replace("</", "<\\/")
                res = self.probe("""
return {example: drafts.indexOf(source.value), recent: recent.length, page: page(), look: look(), theme: theme.value,
        text: source.value.slice(0, 20), backup: !!localStorage.getItem(STORAGE_KEY + ":before-v300")};""",
                                 f'localStorage.setItem("a4-cheatsheet-studio:draft:v1", {payload});')
                self.assertEqual(res["theme"], "bw")
                self.assertTrue(res["backup"])
                self.assertEqual(res["recent"], 0)
                if active == 0:
                    self.assertEqual(res["example"], 0)
                    self.assertEqual(res["look"]["pressed"], "false")
                    self.assert_full_page(res["page"])
                else:
                    self.assertEqual(res["text"], "# 我的网络笔记")
                    self.assertEqual(res["look"]["pressed"], "true")

    def test_first_open_prints_one_a4_page(self):
        with tempfile.TemporaryDirectory() as folder:
            path, pdf = Path(folder) / "studio.html", Path(folder) / "out.pdf"
            path.write_text(HTML, encoding="utf-8")
            self.assertEqual(_run_chrome_pdf(CHROME, path, pdf, 60), 1)
            box = re.search(rb"/MediaBox\s*\[\s*0 0 ([\d.]+) ([\d.]+)", pdf.read_bytes())
            self.assertAlmostEqual(float(box[1]), 595, delta=2)
            self.assertAlmostEqual(float(box[2]), 842, delta=2)


if __name__ == "__main__":
    unittest.main()
