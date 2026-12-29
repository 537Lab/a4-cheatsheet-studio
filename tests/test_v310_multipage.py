"""v3.1: one to eight pages, filled evenly, with one-click extra pages when the notes do not fit."""
import json
from pathlib import Path
import re
import tempfile
import unittest

from measure_layout import _run_chrome_dom_probe, _run_chrome_pdf, resolve_chrome

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "studio.html").read_text(encoding="utf-8")

try:
    CHROME = resolve_chrome()
except FileNotFoundError:
    CHROME = None

HELPERS = """
const pick = (group, value) => document.querySelector(`#${group} button[value="${value}"]`).click();
const choose = (id, value) => { const el = document.getElementById(id); el.value = value; el.onchange(); };
const load = text => { source.value = text; render(); };
// Notes with varied-length text, formulas and tables in numbered chapters (avoids artificial synchronized wrap cliffs).
const notes = (chapters, lines = 12) => "# 多页长稿\\n" + Array.from({length: chapters}, (_, c) => `## 章${c + 1}\\n` +
  Array.from({length: lines}, (_, i) => `- 要点 ${i + 1}：前提条件与结论写清，公式 $x_${i % 9}^2+y^2$${i % 2 ? " 附带边界说明与常见陷阱。" : "。"}`).join("\\n") +
  `\\n\\n$$\\\\sum_{i=1}^{n} x_i = ${c}$$\\n\\n| 项 | 说明 |\\n| --- | --- |\\n| 甲 | 第一种情形 |\\n| 乙 | 第二种情形 |\\n`).join("\\n");
const shown = () => [...document.querySelectorAll(".paper-face")].filter(paper => paper.offsetHeight > 0);
const state = () => ({
  shown: shown().map(paper => paper.dataset.page), active: activeFaces().length, used: activeFaces().map(usedPercent),
  tall: activeFaces().map(tooTall), message: overflow(), disabled: printButton.disabled, usage: usage.textContent, font: Number(font.value),
  chapters: shown().flatMap(paper => [...paper.querySelectorAll("h2")].map(h => [h.textContent, h.className])),
  note: document.getElementById("pages-note").textContent, fit: fit.title
});
const rescueButtons = () => [...rescueBar.querySelectorAll("button")];
"""


@unittest.skipUnless(CHROME, "No Chromium-based browser installed")
class BrowserTests(unittest.TestCase):
    def page(self, folder: str, script: str, before: str = "") -> Path:
        html = HTML.replace("</body>", "<script>" + script + "</script></body>")
        html = html.replace("<script>", "<script>try { localStorage.clear(); } catch {}" + before + "</script><script>", 1)
        path = Path(folder) / "studio.html"
        path.write_text(html, encoding="utf-8")
        return path

    def probe(self, body: str, before: str = "") -> dict:
        with tempfile.TemporaryDirectory() as folder:
            path = self.page(folder, HELPERS + """
let result;
try { result = (() => {""" + body + """})(); } catch (error) { result = {error: String(error.stack || error)}; }
const out = document.createElement("pre");
out.id = "__measure_metrics__";
out.textContent = JSON.stringify(result);
document.body.appendChild(out);""", before)
            return _run_chrome_dom_probe(CHROME, path, 120)

    def test_every_page_count_fills_evenly_without_overflow(self):
        res = self.probe("""
load(notes(36, 5));
const rows = [];
for (const pages of [2, 3, 4, 6, 8, 5, 1]) { pick("pages", pages); fit.click(); rows.push([pages, state()]); }
return {rows};""")
        paper = {1: "单张单面", 2: "1 张 A4 正反面", 3: "2 张 A4，末张单面", 4: "2 张 A4 正反面",
                 5: "3 张 A4，末张单面", 6: "3 张 A4 正反面", 8: "4 张 A4 正反面"}
        for pages, page in res["rows"]:
            with self.subTest(pages=pages):
                print(f"\n{pages} pages: {page['font']}pt", [round(used, 1) for used in page["used"]])
                self.assertEqual(page["shown"], [str(n + 1) for n in range(pages)])
                self.assertEqual(page["active"], pages)
                self.assertEqual((page["message"], page["disabled"], any(page["tall"])), ("", False, False))
                self.assertRegex(page["usage"], rf"^{pages} 页 · 已用 \d+%$")
                self.assertEqual(page["chapters"], [[f"章{n + 1}", f"ch{n % 8 + 1}"] for n in range(36)])
                self.assertEqual(page["note"], f"{pages} 面 · {paper[pages]}")
                self.assertIn(f"当前 {pages} 页", page["fit"])
                if page["font"] < 9.5:  # At the largest size there may simply be too little text.
                    self.assertGreaterEqual(min(page["used"]), 75)
        fonts = {pages: page["font"] for pages, page in res["rows"]}
        self.assertLess(fonts[1], fonts[2])
        self.assertLess(fonts[2], fonts[4])

    def test_chapter_counter_continues_across_pages(self):
        # The browser does not expose counter values, so check that one counter runs over all pages in document order.
        res = self.probe("""
load(notes(24)); pick("pages", 4); fit.click();
return {reset: getComputedStyle(frame).counterReset,
  inner: shown().flatMap(paper => [paper, ...paper.querySelectorAll("*")]).filter(el => getComputedStyle(el).counterReset.includes("chapter")).length,
  perPage: shown().map(paper => paper.querySelectorAll("h2").length),
  numbered: [...document.querySelectorAll(".sheet h2")].filter(h => getComputedStyle(h, "::before").counterIncrement === "chapter 1").length};""")
        self.assertEqual((res["reset"], res["inner"]), ("chapter 0", 0))
        self.assertEqual(res["numbered"], 24)
        self.assertTrue(all(res["perPage"]), res["perPage"])

    def test_manual_breaks_start_new_pages(self):
        res = self.probe("""
load("## 甲\\n内容\\n===\\n## 乙\\n内容\\n===\\n## 丙\\n内容"); pick("pages", 3);
const perPage = () => activeFaces().map(f => [...f.sheet.querySelectorAll("h2")].map(h => h.textContent));
const three = perPage();
pick("pages", 2);
return {three, two: perPage()};""")
        self.assertEqual(res["three"], [["甲"], ["乙"], ["丙"]])
        self.assertEqual(res["two"], [["甲"], ["乙", "丙"]])

    def test_pdf_has_exactly_the_chosen_pages(self):
        for pages, orient in ((3, "portrait"), (4, "portrait"), (4, "landscape"), (8, "portrait")):
            with self.subTest(pages=pages, orient=orient), tempfile.TemporaryDirectory() as folder:
                path = self.page(folder, HELPERS + f'load(notes(40)); pick("orient", "{orient}"); pick("pages", {pages}); fit.click();')
                pdf = Path(folder) / "out.pdf"
                self.assertEqual(_run_chrome_pdf(CHROME, path, pdf, 60), pages)
                boxes = re.findall(rb"/MediaBox\s*\[\s*0 0 ([\d.]+) ([\d.]+)", pdf.read_bytes())
                self.assertTrue(boxes)
                size = (595, 842) if orient == "portrait" else (842, 595)
                for box in boxes:
                    self.assertAlmostEqual(float(box[0]), size[0], delta=2)
                    self.assertAlmostEqual(float(box[1]), size[1], delta=2)

    def test_rescue_bar_adds_pages(self):
        res = self.probe("""
load(notes(60)); pick("pages", 2);
const tries = [];
for (const label of ["加到 3 页", "加到 4 页（2 张正反）"]) {
  pick("pages", 2); font.value = 9.5; font.oninput();
  const before = state(), labels = rescueButtons().map(b => b.textContent);
  rescueButtons().find(b => b.textContent === label).click();
  tries.push({before, labels, after: state(), hidden: rescueBar.hidden, pressed: document.querySelector('#pages [aria-pressed="true"]').value});
}
const offers = {};
font.value = 9.5; load(notes(400, 4));
for (const pages of [1, 3, 7, 8]) {
  pick("pages", pages);
  offers[pages] = rescueButtons().map(b => b.textContent).filter(text => /\\d 页/.test(text));
}
return {tries, offers};""")
        for pages, row in zip((3, 4), res["tries"]):
            with self.subTest(pages=pages):
                self.assertNotEqual(row["before"]["message"], "")
                self.assertIn("加到 3 页", row["labels"])
                self.assertIn("加到 4 页（2 张正反）", row["labels"])
                self.assertEqual((row["after"]["message"], row["hidden"], row["pressed"]), ("", True, str(pages)))
                self.assertEqual(row["after"]["active"], pages)
        self.assertEqual(res["offers"], {"1": ["改用双面 2 页"], "3": ["加到 4 页（2 张正反）"], "7": ["加到 8 页（4 张正反）"], "8": []})

    def test_prompt_grows_with_the_pages(self):
        res = self.probe("""
pick("pages", 4); const normal = buildAIPrompt();
choose("leading", "dense");
return {normal, dense: buildAIPrompt()};""")
        self.assertIn("4 页（2 张 A4 正反面，约 10000 字）", res["normal"])
        self.assertIn("4 页（2 张 A4 正反面），48,000–72,000 字", res["dense"])

    def test_pages_are_saved_and_bad_values_mean_one(self):
        for saved, expected in (("1", 1), ("2", 2), ("6", 6), ("8", 8), ("9", 1), ("0", 1), ("x", 1), (None, 1)):
            with self.subTest(saved=saved):
                payload = json.dumps(json.dumps({"text": "# 我的\n内容", "pages": saved}, ensure_ascii=False), ensure_ascii=False)
                res = self.probe("""
const restored = pageCount;
saveState();
return {restored, saved: JSON.parse(localStorage.getItem(STORAGE_KEY)).pages};""",
                                 f'localStorage.setItem("a4-cheatsheet-studio:draft:v1", {payload});')
                self.assertEqual((res["restored"], res["saved"]), (expected, str(expected)))

    def test_same_size_fits_again_from_scratch(self):
        """A reload lays the notes out from nothing, so the split may not depend on earlier ones."""
        res = self.probe("""
load(notes(50)); pick("pages", 4); fit.click();
const split = () => activeFaces().map(f => f.sheet.children.length);
const first = split(), size = font.value;
pick("pages", 7); pick("pages", 4); const back = split();
render(); return {first, back, fresh: split(), message: overflow(), same: size === font.value};""")
        self.assertEqual(res["back"], res["first"])
        self.assertEqual(res["fresh"], res["first"])
        self.assertEqual((res["message"], res["same"]), ("", True))

    def test_long_notes_fit_in_few_layouts(self):
        """Counts layouts, not milliseconds: the probe runs on virtual time, where clocks stand still during a script."""
        res = self.probe("""
let text = notes(100, 9);
while (text.length < 46000) text += notes(10, 9);
applyDensity("dense"); load(text);
const original = paginate, rows = [];
let calls = 0;
window.paginate = () => { calls++; original(); };
for (const pages of [2, 4, 8]) {
  setPages(pages); calls = 0; autoFit();
  rows.push({pages, calls, message: overflow(), length: text.length});
}
return {rows};""")
        print("\nautoFit:", res["rows"])
        for row in res["rows"]:
            self.assertGreaterEqual(row["length"], 46000)
            self.assertEqual(row["message"], "")
            self.assertGreater(row["calls"], 1)
            self.assertLessEqual(row["calls"], 14)

    def test_toolbar_stays_on_one_row(self):
        # The headless window has a fixed size, so frames of the wanted size stand in for windows.
        literal = json.dumps(HTML, ensure_ascii=False).replace("</", "<\\/").replace("<!--", "<\\!--")
        host = f"""<!doctype html><meta charset="utf-8"><body><script>
(async () => {{
  const rows = [];
  for (const [width, height] of [[1024, 768], [1440, 900]]) {{
    const view = document.createElement("iframe");
    view.style.cssText = `border:0;width:${{width}}px;height:${{height}}px`;
    await new Promise(done => {{ view.onload = done; view.srcdoc = {literal}; document.body.append(view); }});
    rows.push(view.contentWindow.eval(`(() => {{
      document.querySelector('#pages [value="8"]').click();
      const bar = document.querySelector(".toolbar"), box = bar.getBoundingClientRect(), mid = box.top + box.height / 2;
      const buttons = [...bar.querySelectorAll("button")].filter(b => b.offsetWidth && !b.closest(".panel")).map(b => b.getBoundingClientRect());
      document.getElementById("tune-toggle").click();
      const group = document.getElementById("pages"), panel = document.getElementById("tune");
      return {{width: innerWidth, height: box.height, overflow: bar.scrollWidth - bar.clientWidth,
        wrapped: buttons.filter(r => r.top > mid || r.bottom < mid).length,
        pagesRow: new Set([...group.children].map(b => b.offsetTop)).size, panelOverflow: panel.scrollWidth - panel.clientWidth}};
    }})()`));
    view.remove();
  }}
  const out = document.createElement("pre");
  out.id = "__measure_metrics__";
  out.textContent = JSON.stringify({{rows}});
  document.body.append(out);
}})();
</script></body>"""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "host.html"
            path.write_text(host, encoding="utf-8")
            rows = _run_chrome_dom_probe(CHROME, path, 90)["rows"]
        self.assertEqual([row["width"] for row in rows], [1024, 1440])
        for row in rows:
            with self.subTest(width=row["width"]):
                self.assertLessEqual(row["height"], 56)
                self.assertEqual((row["overflow"], row["wrapped"], row["pagesRow"], row["panelOverflow"]), (0, 0, 1, 0))


class MarkupTests(unittest.TestCase):
    def test_page_labels_are_for_the_screen_only(self):
        before, screen = HTML.split("@media screen {")
        self.assertNotIn("attr(data-page)", before)
        self.assertIn('content: "第 " attr(data-page) " / " var(--page-count) " 页"', screen.split("@media print")[0])
        self.assertNotIn("attr(data-page)", screen.split("@media print")[1])

    def test_every_example_has_a_layout(self):
        layouts = re.search(r"const EXAMPLE_LAYOUTS = \[(.*?)\];", HTML, re.S).group(1)
        rows = re.findall(r'\{density: "(normal|compact|dense)", pages: ([1-8])\}', layouts)
        self.assertEqual(len(rows), HTML.count('class="item example"'))


if __name__ == "__main__":
    unittest.main()
