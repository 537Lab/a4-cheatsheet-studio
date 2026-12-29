"""v3.1.1: overflow isolation per page, narrow-table first-column protection, scaled scroll bounds, and storage quota hardening."""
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

PRELUDE = r"""
function check(condition, message) {
  if (!condition) throw new Error(message);
}

function setFont(value) {
  font.value = String(value);
  check(Number(font.value) === value, "字号控件未接受 " + value);
  font.dispatchEvent(new Event("input", {bubbles: true}));
}

function loadScience() {
  openExample(1);
  check(source.value.length >= 46000, "未加载理科全科 46k 示例");
  check(Number(pageCount) === 2, "理科全科初始页数应为 2");
  check(Number(currentCols()) === 4, "理科全科初始栏数应为 4");
}

function pickPages(count) {
  const btn = document.querySelector(`#pages button[value="${count}"]`);
  check(btn, "找不到页数按钮 " + count);
  btn.click();
  check(Number(pageCount) === count, "页数切换失败 " + count);
  check(activeFaces().length === count, "活动页面数量错误 " + count);
}

function pickOrient(value) {
  const btn = document.querySelector(`#orient button[value="${value}"]`);
  check(btn, "找不到方向按钮 " + value);
  btn.click();
  check(landscape() === (value === "landscape"), "方向切换失败 " + value);
}

function printHintHidden() {
  for (const styleSheet of document.styleSheets) {
    for (const rule of styleSheet.cssRules) {
      if (!(rule instanceof CSSMediaRule)) continue;
      if (rule.conditionText !== "print") continue;
      for (const child of rule.cssRules) {
        if (child.selectorText === ".paper-face.over::before" &&
            child.style.display === "none") return true;
      }
    }
  }
  return false;
}

function snapshot() {
  const list = activeFaces();
  return {
    count: Number(pageCount),
    landscape: landscape(),
    font: Number(font.value),
    overflow: overflow(),
    statusOver: usage.classList.contains("over"),
    printDisabled: printButton.disabled,
    printHintHidden: printHintHidden(),
    frameOverflow: getComputedStyle(frame).overflow,
    faces: list.map((face, index) => {
      const {paper, area, sheet} = face;
      const paperRect = paper.getBoundingClientRect();
      const areaRect = area.getBoundingClientRect();
      const sheetRect = sheet.getBoundingClientRect();
      const areaStyle = getComputedStyle(area);
      const paperStyle = getComputedStyle(paper);
      const hint = getComputedStyle(paper, "::before");
      const number = getComputedStyle(paper, "::after");
      const next = list[index + 1];
      const gap = next ? next.paper.getBoundingClientRect().top - paperRect.bottom : null;
      const hintVisible = hint.content !== "none" && hint.content !== "normal" &&
        hint.content !== '""' && hint.display !== "none";
      return {
        page: index + 1,
        areaOverflow: areaStyle.overflow,
        areaOverflowX: areaStyle.overflowX,
        areaOverflowY: areaStyle.overflowY,
        areaPosition: areaStyle.position,
        paperOverflowX: paperStyle.overflowX,
        paperOverflowY: paperStyle.overflowY,
        gap,
        areaInsidePaper:
          areaRect.left >= paperRect.left - 0.5 &&
          areaRect.right <= paperRect.right + 0.5 &&
          areaRect.top >= paperRect.top - 0.5 &&
          areaRect.bottom <= paperRect.bottom + 0.5,
        sheetHeight: sheet.scrollHeight,
        areaHeight: area.clientHeight,
        sheetWidth: sheet.scrollWidth,
        areaWidth: area.clientWidth,
        sheetBottom: sheetRect.bottom,
        areaBottom: areaRect.bottom,
        used: usedPercent(face),
        tall: tooTall(face),
        wide: tooWide(face).length,
        problem: problem(face),
        over: paper.classList.contains("over"),
        hintVisible,
        hintContent: hint.content,
        hintPointerEvents: hint.pointerEvents,
        hintBottom: hint.bottom,
        pageNumberContent: number.content,
        pageNumberPosition: number.position
      };
    })
  };
}

function inspectFirstColumns() {
  const rows = [];
  let tables = 0;
  for (const [page, face] of activeFaces().entries()) {
    for (const table of face.sheet.querySelectorAll("table")) {
      tables++;
      for (const cell of table.querySelectorAll("td:first-child, th:first-child")) {
        if (!cell.nextElementSibling || cell.hasAttribute("colspan")) continue;
        const style = getComputedStyle(cell);
        const em = parseFloat(style.fontSize);
        const usable = cell.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
        const label = cell.textContent.replace(/\s+/g, "");
        const glyphs = [...label];
        const plainLabel = /^[\u3400-\u9fff]{2,8}$/u.test(label) && !cell.querySelector("math, br, table");
        const walker = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT);
        const lineTops = [];
        const range = document.createRange();
        let node;
        while ((node = walker.nextNode())) {
          for (let i = 0; i < node.length; i++) {
            if (!/[\u3400-\u9fff]/u.test(node.data[i])) continue;
            range.setStart(node, i);
            range.setEnd(node, i + 1);
            const rect = range.getBoundingClientRect();
            if (!rect.width || !rect.height) continue;
            if (!lineTops.some(top => Math.abs(top - rect.top) < 0.5)) lineTops.push(rect.top);
          }
        }
        rows.push({
          page: page + 1,
          label,
          chars: glyphs.length,
          plainLabel,
          contentEm: usable / em,
          lines: lineTops.length,
          tight: table.classList.contains("tight"),
          fit: getComputedStyle(table).getPropertyValue("--fit").trim()
        });
      }
    }
  }
  return {tables, rows};
}
"""


def probe(script: str) -> dict:
    reset = "<script>try { localStorage.clear(); } catch {}</script>"
    instrument = (
        "<script>\n"
        "(() => {\n"
        "  function report(value) {\n"
        "    const result = document.createElement('pre');\n"
        "    result.id = '__measure_metrics__';\n"
        "    result.textContent = JSON.stringify(value);\n"
        "    document.body.appendChild(result);\n"
        "  }\n"
        "  try {\n"
        + PRELUDE
        + "\n    const data = (() => {\n"
        + script
        + "\n    })();\n"
        "    report({ok: true, data});\n"
        "  } catch (error) {\n"
        "    report({ok: false, error: String(error), stack: error.stack});\n"
        "  }\n"
        "})();\n"
        "</script>"
    )
    html, heads = re.subn(
        r"(<head\b[^>]*>)",
        lambda match: match.group(1) + reset,
        HTML,
        count=1,
        flags=re.IGNORECASE,
    )
    if heads != 1 or "</body>" not in html:
        raise AssertionError("studio.html 缺少探针注入锚点")
    html = html.replace("</body>", instrument + "\n</body>", 1)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "studio.html"
        path.write_text(html, encoding="utf-8")
        result = _run_chrome_dom_probe(CHROME, path, 120)
    if not result.get("ok"):
        raise AssertionError(result.get("error", str(result)) + "\n" + result.get("stack", ""))
    return result["data"]


@unittest.skipUnless(CHROME, "No Chromium-based browser installed")
class TestV311OverflowIsolation(unittest.TestCase):
    def assert_isolated(self, state):
        self.assertEqual(len(state["faces"]), state["count"])
        self.assertTrue(state["overflow"], state)
        self.assertTrue(state["statusOver"], state)
        self.assertTrue(state["printDisabled"], state)
        self.assertTrue(state["printHintHidden"], state)
        self.assertEqual(state["frameOverflow"], "clip")
        self.assertTrue(any(face["tall"] for face in state["faces"]), state)

        for face in state["faces"]:
            with self.subTest(page=face["page"]):
                self.assertEqual(face["areaOverflow"], "hidden", face)
                self.assertEqual(face["areaOverflowX"], "hidden", face)
                self.assertEqual(face["areaOverflowY"], "hidden", face)
                self.assertEqual(face["areaPosition"], "relative", face)
                self.assertEqual(face["paperOverflowX"], "visible", face)
                self.assertEqual(face["paperOverflowY"], "visible", face)
                self.assertTrue(face["areaInsidePaper"], face)
                self.assertGreater(face["areaHeight"], 0, face)
                self.assertGreater(face["areaWidth"], 0, face)
                self.assertAlmostEqual(
                    face["used"],
                    100 * face["sheetHeight"] / face["areaHeight"],
                    places=6,
                )
                self.assertEqual(
                    face["tall"],
                    face["sheetHeight"] > face["areaHeight"]
                    or face["sheetBottom"] > face["areaBottom"],
                    face,
                )
                self.assertEqual(face["over"], bool(face["problem"]), face)
                self.assertEqual(face["hintVisible"], face["over"], face)
                if face["over"]:
                    self.assertIn("折叠", face["hintContent"], face)
                    self.assertEqual(face["hintPointerEvents"], "none", face)
                    self.assertEqual(face["hintBottom"], "0px", face)
                if face["gap"] is not None:
                    self.assertGreater(face["gap"], 0, face)
                self.assertNotIn(face["pageNumberContent"], ("none", "normal", '""'), face)
                self.assertEqual(face["pageNumberPosition"], "absolute", face)

    def assert_fitted(self, state):
        self.assertFalse(state["overflow"], state)
        self.assertFalse(state["statusOver"], state)
        self.assertFalse(state["printDisabled"], state)
        self.assertEqual(len(state["faces"]), state["count"])
        for face in state["faces"]:
            with self.subTest(page=face["page"]):
                self.assertFalse(face["problem"], face)
                self.assertFalse(face["over"], face)
                self.assertFalse(face["hintVisible"], face)
                self.assertFalse(face["tall"], face)
                self.assertEqual(face["wide"], 0, face)
                self.assertLessEqual(face["sheetHeight"], face["areaHeight"], face)
                self.assertLessEqual(face["sheetBottom"], face["areaBottom"] + 0.5, face)
                self.assertLessEqual(face["sheetWidth"], face["areaWidth"], face)

    def test_science_895_overflow_and_autofit(self):
        data = probe(r"""
            loadScience();
            setFont(8.95);
            const over = snapshot();
            autoFit();
            return {over, fitted: snapshot()};
        """)
        over = data["over"]
        self.assertEqual(over["count"], 2)
        self.assertEqual(over["font"], 8.95)
        self.assert_isolated(over)
        first = over["faces"][0]
        self.assertGreater(first["used"], 300, first)
        self.assertTrue(first["over"], first)
        self.assertTrue(first["tall"], first)
        self.assertGreater(first["sheetHeight"], first["areaHeight"], first)
        self.assertGreater(first["sheetBottom"], first["areaBottom"], first)
        self.assertTrue(first["hintVisible"], first)

        fitted = data["fitted"]
        self.assertEqual(fitted["count"], 2)
        self.assert_fitted(fitted)
        self.assertGreaterEqual(fitted["font"], 4.30, fitted)

    def test_extreme_multipage_isolation(self):
        for pages, horizontal in ((2, False), (4, False), (8, False), (2, True), (4, True), (8, True)):
            with self.subTest(pages=pages, landscape=horizontal):
                data = probe(
                    "loadScience();\n"
                    f"pickPages({pages});\n"
                    + ('pickOrient("landscape");\n' if horizontal else "")
                    + r"""
                    setFont(9.5);
                    const over = snapshot();
                    autoFit();
                    return {over, fitted: snapshot()};
                    """
                )
                over = data["over"]
                self.assertEqual(over["count"], pages)
                self.assertEqual(over["landscape"], horizontal)
                self.assertEqual(over["font"], 9.5)
                self.assert_isolated(over)
                fitted = data["fitted"]
                self.assertEqual(fitted["count"], pages)
                self.assertEqual(fitted["landscape"], horizontal)
                self.assert_fitted(fitted)

    def test_all_examples_fit_without_crushed_first_columns(self):
        data = probe(r"""
            const out = [];
            for (let i = 0; i < drafts.length; i++) {
              openExample(i);
              out.push({index: i, layout: snapshot(), columns: inspectFirstColumns()});
            }
            return out;
        """)
        for entry in data:
            with self.subTest(example=entry["index"]):
                self.assert_fitted(entry["layout"])
                if entry["index"] == 1:
                    self.assertGreaterEqual(entry["layout"]["font"], 4.30)
                    labels = [row for row in entry["columns"]["rows"] if row["plainLabel"]]
                    self.assertTrue(any(row["chars"] >= 4 for row in labels))
                    crushed = [
                        row for row in labels
                        if row["lines"] == 0
                        or row["contentEm"] < 1.75
                        or row["lines"] > (row["chars"] + 1) // 2
                    ]
                    self.assertEqual(crushed, [], json.dumps(crushed, ensure_ascii=False, indent=2))

    def test_horizontal_clipping_preserves_measurement(self):
        data = probe(r"""
            loadScience();
            autoFit();
            const face = activeFaces()[0];
            const {sheet, area} = face;
            const table = document.createElement("table");
            table.innerHTML = "<tbody><tr><td>超宽测量</td></tr></tbody>";
            table.style.width = (area.clientWidth * 2) + "px";
            sheet.appendChild(table);
            const hidden = {
              sheetWidth: sheet.scrollWidth,
              tableWidth: table.scrollWidth,
              areaWidth: area.clientWidth,
              wide: tooWide(face).some(item => item.el === table),
              problem: problem(face),
              overflow: getComputedStyle(area).overflow
            };
            area.style.overflow = "visible";
            const visible = {
              sheetWidth: sheet.scrollWidth,
              tableWidth: table.scrollWidth,
              wide: tooWide(face).some(item => item.el === table)
            };
            return {hidden, visible};
        """)
        self.assertEqual(data["hidden"]["overflow"], "hidden")
        self.assertTrue(data["hidden"]["wide"], data["hidden"])
        self.assertTrue(data["hidden"]["problem"], data["hidden"])
        self.assertEqual(data["hidden"]["sheetWidth"], data["visible"]["sheetWidth"])
        self.assertEqual(data["hidden"]["tableWidth"], data["visible"]["tableWidth"])

    def test_hand_outline_survives_clipping(self):
        data = probe(r"""
            loadScience();
            setTheme("hand");
            const {area} = activeFaces()[0];
            const style = getComputedStyle(area);
            return {
              overflow: style.overflow,
              outlineStyle: style.outlineStyle,
              outlineWidth: parseFloat(style.outlineWidth),
              outlineOffset: parseFloat(style.outlineOffset),
              background: style.backgroundImage
            };
        """)
        self.assertEqual(data["overflow"], "hidden")
        self.assertEqual(data["outlineStyle"], "solid")
        self.assertGreater(data["outlineWidth"], 0)
        self.assertGreater(data["outlineOffset"], 0)
        self.assertIn("repeating-linear-gradient", data["background"])

    def test_scaled_multipage_canvas_has_no_phantom_scroll_void(self):
        data = probe(r"""
            loadScience();
            pickPages(8);
            const canvas = document.querySelector(".canvas");
            canvasWidth = 420;
            scalePreview();
            const frameH = parseFloat(frame.style.height);
            return {
              frameH,
              papersH: papers.offsetHeight,
              canvasScrollH: canvas.scrollHeight,
              ratio: canvas.scrollHeight / frameH
            };
        """)
        self.assertLess(data["frameH"], data["papersH"] * 0.7)
        self.assertLess(data["canvasScrollH"], data["frameH"] + 120, data)

    def test_partial_paste_in_example_keeps_surrounding_text(self):
        data = probe(r"""
            openExample(0);
            const before = source.value;
            source.setSelectionRange(10, 10);
            const ev = new Event("paste", {bubbles: true, cancelable: true});
            Object.defineProperty(ev, "clipboardData", {
              value: {getData: type => type === "text/plain" ? "【插词】" : ""}
            });
            source.dispatchEvent(ev);
            return {beforeLen: before.length, afterLen: source.value.length, hasInsert: source.value.includes("【插词】")};
        """)
        self.assertTrue(data["hasInsert"])
        self.assertGreater(data["afterLen"], data["beforeLen"])

    def test_quota_trims_oldest_history_first(self):
        for keep in (2, 0):
            with self.subTest(keep=keep):
                data = probe(f"const keep = {keep};\n" + r"""
                    loadScience();
                    source.value += "\n当前编辑内容必须保留";
                    const current = source.value;
                    const history = [
                      {text: "最新-" + "甲".repeat(2000)},
                      {text: "次新-" + "乙".repeat(2000)},
                      {text: "较旧-" + "丙".repeat(2000)},
                      {text: "最旧-" + "丁".repeat(2000)}
                    ];
                    recent.splice(0, recent.length, ...history);
                    const original = Storage.prototype.setItem;
                    const attempts = [];
                    let limit;
                    Storage.prototype.setItem = function(key, value) {
                      if (key !== STORAGE_KEY) return original.call(this, key, value);
                      const state = JSON.parse(value);
                      if (limit === undefined) {
                        limit = JSON.stringify({...state, recent: history.slice(0, keep)}).length;
                      }
                      attempts.push({
                        labels: state.recent.map(item => item.text.slice(0, 2)),
                        current: state.text === current,
                        size: value.length
                      });
                      if (value.length > limit) {
                        throw new DOMException("测试配额不足", "QuotaExceededError");
                      }
                      return original.call(this, key, value);
                    };
                    try { saveState(); } finally { Storage.prototype.setItem = original; }
                    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY));
                    return {
                      attempts,
                      limit,
                      savedCurrent: saved.text === current,
                      savedLabels: saved.recent.map(item => item.text.slice(0, 2)),
                      memoryLabels: recent.map(item => item.text.slice(0, 2)),
                      pages: saved.pages,
                      font: saved.font,
                      currentFont: font.value
                    };
                """)
                labels = ["最新", "次新", "较旧", "最旧"]
                self.assertEqual(len(data["attempts"]), 5 - keep, data)
                for index, attempt in enumerate(data["attempts"]):
                    self.assertEqual(attempt["labels"], labels[:4 - index])
                    self.assertTrue(attempt["current"], attempt)
                self.assertTrue(data["savedCurrent"], data)
                self.assertEqual(data["savedLabels"], labels[:keep])
                self.assertEqual(data["memoryLabels"], labels[:keep])

    def test_unwritable_storage_shows_nonblocking_toast_once(self):
        data = probe(r"""
            loadScience();
            recent.splice(0, recent.length, {text: "最新"}, {text: "最旧"});
            const current = source.value;
            const previous = localStorage.getItem(STORAGE_KEY);
            const original = Storage.prototype.setItem;
            const attempts = [];
            Storage.prototype.setItem = function(key, value) {
              if (key !== STORAGE_KEY) return original.call(this, key, value);
              attempts.push(JSON.parse(value).recent.length);
              throw new DOMException("存储不可用", "QuotaExceededError");
            };
            try {
              saveState();
            } finally {
              Storage.prototype.setItem = original;
            }
            return {
              attempts,
              toastHidden: aiToast.hidden,
              toastText: aiToast.textContent,
              currentKept: source.value === current,
              previousKept: localStorage.getItem(STORAGE_KEY) === previous,
              historyLength: recent.length
            };
        """)
        self.assertEqual(data["attempts"], [2, 1, 0])
        self.assertFalse(data["toastHidden"])
        self.assertIn("未能自动保存", data["toastText"])
        self.assertTrue(data["currentKept"])
        self.assertTrue(data["previousKept"])
        self.assertEqual(data["historyLength"], 2)

    def test_font_input_measures_synchronously_and_change_flushes(self):
        data = probe(r"""
            loadScience();
            const original = Storage.prototype.setItem;
            const originalTimeout = window.setTimeout;
            const originalClear = window.clearTimeout;
            const writes = [];
            const pending = new Map();
            let nextId = -1;
            Storage.prototype.setItem = function(key, value) {
              if (key === STORAGE_KEY) writes.push(JSON.parse(value).font);
              return original.call(this, key, value);
            };
            window.setTimeout = function(callback, delay, ...args) {
              if (callback !== saveState) return originalTimeout.call(window, callback, delay, ...args);
              const id = nextId--;
              pending.set(id, {callback, delay});
              return id;
            };
            window.clearTimeout = function(id) {
              if (!pending.delete(id)) originalClear.call(window, id);
            };
            try {
              const measured = [];
              for (const value of [8.75, 8.85, 8.95]) {
                setFont(value);
                measured.push({
                  size: document.getElementById("size").textContent,
                  over: usage.classList.contains("over"),
                  disabled: printButton.disabled,
                  pending: pending.size,
                  writes: writes.length
                });
              }
              const delay = [...pending.values()][0].delay;
              font.dispatchEvent(new Event("change", {bubbles: true}));
              const afterChange = {
                writes: [...writes],
                pending: pending.size,
                saved: JSON.parse(localStorage.getItem(STORAGE_KEY)).font
              };
              setFont(9.5);
              const delayed = [...pending.entries()];
              check(delayed.length === 1, "防抖任务数量错误");
              const [id, task] = delayed[0];
              pending.delete(id);
              task.callback();
              return {
                measured,
                delay,
                afterChange,
                afterDelay: {writes: [...writes], saved: JSON.parse(localStorage.getItem(STORAGE_KEY)).font}
              };
            } finally {
              Storage.prototype.setItem = original;
              window.setTimeout = originalTimeout;
              window.clearTimeout = originalClear;
            }
        """)
        for sample, size in zip(data["measured"], ("8.75 pt", "8.85 pt", "8.95 pt")):
            self.assertEqual(sample["size"], size)
            self.assertTrue(sample["over"], sample)
            self.assertTrue(sample["disabled"], sample)
            self.assertEqual(sample["pending"], 1)
            self.assertEqual(sample["writes"], 0)
        self.assertEqual(data["delay"], 250)
        self.assertEqual(data["afterChange"]["writes"], ["8.95"])
        self.assertEqual(data["afterChange"]["pending"], 0)
        self.assertEqual(data["afterDelay"]["writes"], ["8.95", "9.5"])

    def test_overflow_pdf_still_produces_exact_page_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            html = HTML.replace("</body>", "<script>openExample(1); font.value='8.95'; measure();</script></body>")
            path = Path(tmp) / "studio.html"
            path.write_text(html, encoding="utf-8")
            pdf = Path(tmp) / "overflow.pdf"
            self.assertEqual(_run_chrome_pdf(CHROME, path, pdf, 60), 2)

    def test_studio_and_site_are_byte_identical(self):
        self.assertEqual(
            (ROOT / "studio.html").read_bytes(),
            (ROOT / "site" / "index.html").read_bytes(),
        )


if __name__ == "__main__":
    unittest.main()
