"""v2.1.0: Ultra-dense A4 cheatsheet mode (3.0pt floor, 1-3mm margins, 6 columns, 1.05 dense leading, preset button)."""
from __future__ import annotations

import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "studio.html").read_text(encoding="utf-8")


class V210DenseTests(unittest.TestCase):
    def test_v210_controls_and_css_present(self):
        self.assertIn('min="3.0" max="9.5" step="0.05"', HTML)
        self.assertIn('id="preset-dense"', HTML)
        self.assertIn('<button aria-pressed="false" value="6">6</button>', HTML)
        self.assertIn('<option value="dense">极密</option>', HTML)
        for mm in ("1", "2", "3", "4", "5", "7", "9"):
            self.assertIn(f'<option value="{mm}">', HTML)
        self.assertIn(".dense { --leading: 1.05; --gap: .09em; --colgap: 1.3mm; }", HTML)
        self.assertIn("function applyDensity(name)", HTML)
        self.assertIn("切换到极限高密", HTML)

    def test_v210_site_index_in_sync(self):
        site_html = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
        self.assertEqual(HTML, site_html, "site/index.html must match studio.html")

    def test_v210_dense_state_round_trip(self):
        script = HTML.split("<script>")[1].split("</script>")[0]
        parser = script[:script.index("function render(")] if False else script[:script.index('const source = document.getElementById("source");')]
        state = script[script.index("const STORAGE_KEY"):script.index("function activeFaces()")]
        saved = {
            "active": 0, "text": "# 极密测试", "orient": "landscape", "cols": "6",
            "pages": "1", "pad": "2", "leading": "dense", "font": "4.2", "theme": "color",
        }
        stubs = f"""
const classList = () => {{ const on = new Set(); return {{on, contains: c => on.has(c), toggle: (c, v) => v ? on.add(c) : on.delete(c)}}; }};
const buttons = (values, pressed) => values.map(value => {{
  const attrs = {{"aria-pressed": String(value === pressed)}};
  return {{value, setAttribute: (k, v) => {{ attrs[k] = String(v); }}, getAttribute: k => attrs[k]}};
}});
const style = {{setProperty(k, v) {{ this[k] = v; }}}};
const frame = {{classList: classList(), style}};
const source = {{value: ""}}, fit = {{}}, pageStyle = {{}};
const pad = {{value: "7"}}, font = {{value: "8.5", min: "3.0", max: "9.5"}}, theme = {{value: "color"}}, leading = {{value: "normal"}};
frame.classList.on.add("theme-color");
const columns = buttons(["2", "3", "4", "5", "6"], "3"), orients = buttons(["portrait", "landscape"], "portrait");
const pageButtons = buttons(["1", "2"], "1"), themeChips = buttons(["color", "bw", "hand"], "color");
let stored = {json.dumps(json.dumps(saved, ensure_ascii=False), ensure_ascii=False)};
const localStorage = {{getItem: () => stored, setItem: (_, v) => {{ stored = v; }}}};
"""
        out = subprocess.check_output(
            ["node", "-e", parser + stubs + state + """
loadState();
saveState();
console.log(JSON.stringify({classes: [...frame.classList.on], cols: style["--cols"], pad: style["--pad"], out: JSON.parse(stored)}));
"""],
            text=True,
        )
        res = json.loads(out)
        self.assertEqual(res["cols"], "6")
        self.assertEqual(res["pad"], "2mm")
        self.assertIn("dense", res["classes"])
        self.assertEqual(res["out"]["font"], "4.2")
        self.assertEqual(res["out"]["leading"], "dense")


if __name__ == "__main__":
    unittest.main()
