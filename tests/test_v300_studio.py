"""v3.0: one-row toolbar, 我的笔记 with a blank start, three densities and the examples card."""
import json
from pathlib import Path
import tempfile
import unittest

from measure_layout import _run_chrome_dom_probe, resolve_chrome

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "studio.html").read_text(encoding="utf-8")

try:
    CHROME = resolve_chrome()
except FileNotFoundError:
    CHROME = None


@unittest.skipUnless(CHROME, "No Chromium-based browser installed")
class BrowserTests(unittest.TestCase):
    def probe(self, body: str, width: int = 1024, height: int = 768) -> dict:
        """Run body inside the studio in a frame of the given size, so media queries and vh follow it."""
        code = """(async () => {
const byId = id => document.getElementById(id);
const page = () => ({font: Number(font.value), used: faces[0].sheet.scrollHeight / faces[0].area.clientHeight,
  rawCount: document.querySelectorAll(".sheet .raw").length, message: overflow(), pages: duplex() ? 2 : 1});
const pressed = () => ["normal", "compact", "dense"].filter(n => byId("preset-" + n).getAttribute("aria-pressed") === "true");
""" + body + "})()"
        studio = HTML.replace("<script>", "<script>try { localStorage.clear(); } catch {}</script><script>", 1)
        literal = lambda text: json.dumps(text, ensure_ascii=False).replace("</", "<\\/").replace("<!--", "<\\!--")
        host = f"""<!doctype html><meta charset="utf-8"><body><script>
const view = document.createElement("iframe");
view.style.cssText = "border:0;width:{width}px;height:{height}px";
view.onload = async () => {{
  let result;
  try {{ result = await view.contentWindow.eval({literal(code)}); }}
  catch (error) {{ result = {{error: String(error.stack || error)}}; }}
  view.remove();
  const out = document.createElement("pre");
  out.id = "__measure_metrics__";
  out.textContent = JSON.stringify(result);
  document.body.appendChild(out);
}};
view.srcdoc = {literal(studio)};
document.body.appendChild(view);
</script></body>"""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "host.html"
            path.write_text(host, encoding="utf-8")
            return _run_chrome_dom_probe(CHROME, path, 90)

    def test_bars_stay_on_one_row_without_clipping(self):
        for width, height in ((1024, 768), (1440, 900)):
            with self.subTest(width=width):
                res = self.probe("""
const bars = {};
for (const name of ["toolbar", "editor-head", "ai-bar", "status"]) {
  const bar = document.querySelector("." + name), box = bar.getBoundingClientRect();
  const items = [...bar.querySelectorAll("button, .brand, label, output, #count")].filter(el => el.offsetWidth);
  bars[name] = {
    height: box.height, overflow: bar.scrollWidth - bar.clientWidth,
    clipped: items.filter(el => el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).display !== "inline").map(el => el.textContent.trim()),
    // Every item crosses the middle of the bar, so nothing wrapped to another line.
    wrapped: items.filter(el => { const r = el.getBoundingClientRect(), mid = box.top + box.height / 2; return r.top > mid || r.bottom < mid; })
      .map(el => el.textContent.trim()),
    outside: items.filter(el => { const r = el.getBoundingClientRect(); return r.left < box.left - 1 || r.right > box.right + 1; })
      .map(el => el.textContent.trim())
  };
}
return {bars, write: source.offsetHeight / document.querySelector(".editor").offsetHeight,
  bottom: document.querySelector(".status").getBoundingClientRect().bottom, view: innerHeight, width: innerWidth};""", width, height)
                print(f"\n{width}x{height}:", res)
                self.assertEqual(res["width"], width)
                for name, bar in res["bars"].items():
                    self.assertLessEqual(bar["height"], 60, name)
                    self.assertLessEqual(bar["overflow"], 0, name)
                    self.assertEqual((bar["clipped"], bar["wrapped"], bar["outside"]), ([], [], []), name)
                self.assertGreaterEqual(res["write"], .85)
                self.assertAlmostEqual(res["bottom"], res["view"], delta=1)

    def test_new_blank_gives_an_empty_page_with_a_guide(self):
        res = self.probe("""
const guide = byId("empty"), before = guide.offsetHeight;
source.value = "# 我自己的笔记\\n内容"; render();
byId("new-blank").click();
const blank = {text: source.value, guide: guide.offsetHeight > 0, words: guide.textContent, focused: document.activeElement === source,
  paste: byId("empty-paste").offsetHeight > 0, blocks: blocks.length, over: overflow(), count: byId("count").textContent};
byId("examples-toggle").click();
const listed = byId("recent").textContent;
document.querySelector("#recent button").click();
const restored = source.value, closed = byId("examples").hidden, hidden = guide.offsetHeight;
byId("new-blank").click(); byId("empty-example").click();
return {before, blank, listed, restored, closed, hidden, example: drafts.indexOf(source.value), page: page()};""")
        self.assertEqual((res["before"], res["hidden"]), (0, 0))
        blank = res["blank"]
        self.assertEqual((blank["text"], blank["blocks"], blank["over"], blank["count"]), ("", 0, "", "0 字符"))
        self.assertTrue(blank["guide"] and blank["paste"] and blank["focused"])
        self.assertIn("贴入 AI 整理的笔记，或直接拖入 .md / .txt 文件", blank["words"])
        self.assertIn("我自己的笔记", res["listed"])
        self.assertEqual((res["restored"], res["closed"]), ("# 我自己的笔记\n内容", True))
        self.assertEqual(res["example"], 0)
        self.assertGreaterEqual(res["page"]["used"], .94)

    def test_import_keeps_the_notes_it_replaces(self):
        res = self.probe("""
source.value = "# 旧笔记\\n内容"; render();
await source.ondrop({preventDefault() {}, dataTransfer: {files: [new File(["# 新笔记\\n内容"], "a.md")]}});
return {text: source.value, recent: recent.map(note => note.text)};""")
        self.assertEqual(res, {"text": "# 新笔记\n内容", "recent": ["# 旧笔记\n内容"]})

    def test_dense_makes_the_long_example_larger_and_says_so(self):
        res = self.probe("""
examples[1].click(); byId("preset-normal").click();
const step = () => ({...page(), pressed: pressed(), note: densityNote.textContent, pad: pad.value, cols: currentCols()});
const normal = step();
byId("preset-dense").click(); const dense = step();
byId("preset-normal").click(); const back = step();
byId("preset-compact").click(); const compact = step();
byId("preset-dense").click(); byId("preset-dense").click(); const again = step();
return {length: source.value.length, normal, dense, back, compact, again};""")
        print("\ndensity:", res)
        self.assertGreater(res["length"], 23000)
        self.assertEqual([res[k]["pressed"] for k in ("normal", "dense", "back", "compact", "again")],
                         [["normal"], ["dense"], ["normal"], ["compact"], ["compact"]])
        self.assertEqual((res["dense"]["message"], res["normal"]["message"]), ("", ""))
        self.assertGreater(res["dense"]["font"], res["normal"]["font"] * 1.25)
        self.assertIn(f"字号 {res['normal']['font']:.2f}pt → {res['dense']['font']:.2f}pt（+", res["dense"]["note"])
        self.assertIn("更清晰", res["dense"]["note"])
        self.assertTrue(res["dense"]["note"].startswith("极限高密（2mm 边距 · 1.05 行距 · 4 栏）"))
        for key in ("font", "pad", "cols"):
            self.assertEqual(res["back"][key], res["normal"][key])
            self.assertEqual(res["again"][key], res["compact"][key])
        self.assertEqual((res["compact"]["pad"], res["compact"]["cols"]), ("4", "3"))

    def test_short_notes_show_the_room_left(self):
        note = self.probe('byId("preset-dense").click(); return {note: densityNote.textContent};')["note"]
        self.assertRegex(note, r"按 4\.5pt 还能再贴约 ([\d,]+|[\d.]+ 万) ?字符$")

    def test_examples_card_loads_full_pages_and_closes(self):
        res = self.probe("""
const rows = [];
for (const index of [1, 2, 3, 0]) {
  byId("examples-toggle").click();
  const open = examples[index].offsetHeight > 0, size = examples[index].querySelector("small").textContent;
  examples[index].click();
  rows.push([index, open, byId("examples").hidden, size, source.value.length, page()]);
}
return rows;""")
        for index, opened, closed, size, length, page in res:
            with self.subTest(example=index):
                self.assertTrue(opened and closed)
                self.assertTrue(size.startswith(f"{length:,} 字符"))
                self.assertEqual((page["rawCount"], page["message"], page["pages"]), (0, "", 2 if index == 1 else 1))
                self.assertGreaterEqual(page["used"], .94)

    def test_settings_card_and_theme_chips(self):
        res = self.probe("""
const button = byId("tune-toggle"), panel = byId("tune"), shown = () => [button.getAttribute("aria-expanded"), panel.offsetHeight > 0];
const steps = [shown()];
button.click(); steps.push(shown());
const box = panel.getBoundingClientRect(), inside = box.left >= 0 && box.right <= innerWidth && box.bottom <= innerHeight;
panel.querySelector('#columns [value="4"]').click(); steps.push(shown());
document.dispatchEvent(new KeyboardEvent("keydown", {key: "Escape"})); steps.push(shown());
button.click(); source.dispatchEvent(new PointerEvent("pointerdown", {bubbles: true})); steps.push(shown());
document.querySelector('#theme-chips [value="bw"]').click();
return {steps, inside, cols: currentCols(), pressed: pressed(), theme: theme.value, bw: frame.classList.contains("bw")};""")
        closed, opened = ["false", False], ["true", True]
        self.assertEqual(res["steps"], [closed, opened, opened, closed, closed])
        self.assertTrue(res["inside"])
        self.assertEqual((res["cols"], res["pressed"], res["theme"], res["bw"]), ("4", [], "bw", True))


if __name__ == "__main__":
    unittest.main()
