"""Chrome integration tests for the v3.2.0 automatic page matcher."""

import json
import re
import tempfile
import unittest
from pathlib import Path

from measure_layout import _run_chrome_dom_probe, _run_chrome_pdf, resolve_chrome


ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "studio.html").read_text(encoding="utf-8")
try:
    CHROME = resolve_chrome()
except FileNotFoundError:
    CHROME = None
DRAFT_KEY = "a4-cheatsheet-studio:draft:v1"


COMMON = r"""
const byId = id => document.getElementById(id);

function click(id) {
    const element = byId(id);
    if (!element) throw new Error(`Missing #${id}`);
    if (element.disabled) throw new Error(`Disabled #${id}`);
    element.click();
}

function changeFont(size) {
    const slider = byId("font");
    slider.value = String(size);
    slider.dispatchEvent(new Event("input", {bubbles: true}));
}

function visible(element) {
    if (!element || !element.getClientRects().length) return false;
    const style = getComputedStyle(element);
    return style.visibility !== "hidden" && style.display !== "none";
}

function rescueButton() {
    return Array.from(document.querySelectorAll("button")).find(
        button => button.textContent.trim() === "自动匹配最佳页数"
            && visible(button)
    );
}

function renderedPages() {
    const candidates = [
        ".page", ".sheet", "[data-page]", ".paper"
    ];
    for (const selector of candidates) {
        const pages = Array.from(document.querySelectorAll(selector)).filter(
            element => visible(element)
                && !element.closest(".toolbar, .status, #tune")
                && element.getBoundingClientRect().height > 100
        );
        if (pages.length) return pages;
    }
    throw new Error("Cannot locate the rendered paper pages");
}

function snapshot() {
    const current = Array.from(
        document.querySelectorAll('#pages button:not([value="auto"]).current')
    );
    const status = document.querySelector(".status");
    return {
        auto: autoPages,
        chosen: fontChosen,
        count: pageCount,
        font: Number(byId("font").value),
        overflow: overflow(),
        bottom: byId("auto-pages").getAttribute("aria-pressed"),
        option: document.querySelector(
            '#pages button[value="auto"]'
        ).getAttribute("aria-pressed"),
        current: current.map(button => ({
            value: Number(button.value),
            pressed: button.getAttribute("aria-pressed")
        })),
        pagesNote: byId("pages-note").textContent.trim(),
        densityNote: byId("density-note").textContent.trim(),
        over: Boolean(document.querySelector(".status.over, .status .over"))
            || Boolean(status && status.classList.contains("over")),
        statusText: status ? status.innerText.trim() : "",
        rescue: Boolean(rescueButton())
    };
}

function replaceByPaste(text) {
    const editor = byId("source");
    editor.focus();
    editor.select();
    const clipboard = new DataTransfer();
    clipboard.setData("text/plain", text);
    const event = new ClipboardEvent("paste", {
        clipboardData: clipboard,
        bubbles: true,
        cancelable: true
    });
    const useDefault = editor.dispatchEvent(event);
    if (useDefault) {
        // Synthetic paste events do not perform the browser's default edit.
        editor.setRangeText(
            text, editor.selectionStart, editor.selectionEnd, "end"
        );
        editor.dispatchEvent(new InputEvent("input", {
            bubbles: true,
            inputType: "insertFromPaste",
            data: text
        }));
    }
}

function note(length) {
    const line = "物理笔记：速度、时间和距离之间的关系。实验记录与计算结果。\n";
    return line.repeat(Math.ceil(length / line.length)).slice(0, length);
}

function captureTimers(action) {
    const nativeSet = window.setTimeout;
    const nativeClear = window.clearTimeout;
    const pending = new Map();
    let next = -1;
    window.setTimeout = (callback, delay = 0, ...args) => {
        const id = next--;
        pending.set(id, {callback, delay: Number(delay), args});
        return id;
    };
    window.clearTimeout = id => {
        if (!pending.delete(id)) nativeClear.call(window, id);
    };
    try {
        action();
        const before = snapshot();
        const scheduled = pending.size;
        const timers = Array.from(pending.entries()).sort(
            (a, b) => a[1].delay - b[1].delay
        );
        for (const [id, timer] of timers) {
            if (!pending.delete(id)) continue;
            timer.callback.apply(window, timer.args);
        }
        return {before, scheduled, after: snapshot()};
    } finally {
        window.setTimeout = nativeSet;
        window.clearTimeout = nativeClear;
    }
}

function openAutoExample() {
    openExample(1);
    click("auto-pages");
}
"""


LAYOUT = r"""
function measureRow(win, selector) {
    const doc = win.document;
    const row = doc.querySelector(selector);
    if (!row) throw new Error(`Missing ${selector}`);
    const rect = row.getBoundingClientRect();
    const shown = element => {
        const style = win.getComputedStyle(element);
        return element.getClientRects().length > 0
            && style.display !== "none"
            && style.visibility !== "hidden";
    };
    const children = Array.from(row.children).filter(element => {
        if (!shown(element)) return false;
        const position = win.getComputedStyle(element).position;
        return position !== "absolute" && position !== "fixed";
    });
    const boxes = children.map(element => element.getBoundingClientRect());
    const violations = [];
    const tolerance = 1;
    if (!shown(row) || !rect.width || !rect.height || !boxes.length) {
        violations.push("row has no visible content");
    }
    if (row.scrollWidth > row.clientWidth + tolerance) {
        violations.push(`scrollWidth ${row.scrollWidth} > ${row.clientWidth}`);
    }
    if (row.scrollHeight > row.clientHeight + tolerance) {
        violations.push(`scrollHeight ${row.scrollHeight} > ${row.clientHeight}`);
    }
    if (rect.left < -tolerance || rect.right > win.innerWidth + tolerance) {
        violations.push("row extends beyond viewport");
    }
    if (boxes.length && Math.max(...boxes.map(box => box.top))
            >= Math.min(...boxes.map(box => box.bottom))) {
        violations.push("children occupy different lines");
    }
    for (const [index, box] of boxes.entries()) {
        if (box.left < rect.left - tolerance
                || box.right > rect.right + tolerance
                || box.top < rect.top - tolerance
                || box.bottom > rect.bottom + tolerance) {
            violations.push(`child ${index} outside row`);
        }
    }
    const controls = Array.from(
        row.querySelectorAll("button, label, select, [role=button]")
    ).filter(control => shown(control) && (selector.includes("#tune") || !control.closest(".panel")));
    for (const control of controls) {
        const label = control.id || control.textContent.trim().slice(0, 30);
        const box = control.getBoundingClientRect();
        if (box.left < rect.left - tolerance
                || box.right > rect.right + tolerance
                || box.top < rect.top - tolerance
                || box.bottom > rect.bottom + tolerance) {
            violations.push(`${label} outside row`);
        }
        if (control.clientWidth
                && control.scrollWidth > control.clientWidth + tolerance) {
            violations.push(`${label} clipped horizontally`);
        }
        if (control.clientHeight
                && control.scrollHeight > control.clientHeight + tolerance) {
            violations.push(`${label} clipped vertically`);
        }
        const walker = doc.createTreeWalker(
            control, win.NodeFilter.SHOW_TEXT
        );
        while (walker.nextNode()) {
            const node = walker.currentNode;
            if (!node.textContent.trim()) continue;
            const range = doc.createRange();
            range.selectNodeContents(node);
            const lines = Array.from(range.getClientRects()).filter(
                line => line.width > 0 && line.height > 0
            );
            if (lines.length > 1 && Math.max(...lines.map(line => line.top))
                    >= Math.min(...lines.map(line => line.bottom))) {
                violations.push(`${label} text wraps`);
            }
        }
    }
    return {
        selector,
        width: rect.width,
        height: rect.height,
        children: children.length,
        violations
    };
}

async function layoutAt(width, height, markup) {
    const frame = document.createElement("iframe");
    frame.style.cssText =
        `position:absolute;left:0;top:0;border:0;width:${width}px;height:${height}px`;
    const loaded = new Promise(resolve => {
        frame.onload = resolve;
    });
    frame.srcdoc = markup;
    document.body.appendChild(frame);
    await loaded;
    const win = frame.contentWindow;
    const doc = win.document;
    await doc.fonts.ready;
    const bottom = doc.querySelector(".status #auto-pages");
    const preRows = [".toolbar", ".status"].map(selector => measureRow(win, selector));
    const tune = doc.getElementById("tune");
    if (!tune) throw new Error("Missing #tune");
    if (tune.tagName === "DETAILS") {
        tune.open = true;
    } else if (tune.tagName === "DIALOG" && !tune.open) {
        tune.showModal();
    } else if (tune.hasAttribute("popover") && !tune.matches(":popover-open")) {
        tune.showPopover();
    } else if (!doc.getElementById("pages").getClientRects().length) {
        const opener = doc.querySelector(
            '[aria-controls="tune"], [popovertarget="tune"]'
        ) || Array.from(doc.querySelectorAll("button")).find(
            button => button.textContent.includes("排版微调")
        );
        if (!opener) throw new Error("Cannot open the tuning panel");
        opener.click();
    }
    const option = doc.querySelector('#tune #pages button[value="auto"]');
    const result = {
        viewport: [win.innerWidth, win.innerHeight],
        bottom: Boolean(bottom && bottom.getClientRects().length
            && win.getComputedStyle(bottom).visibility !== "hidden"),
        option: Boolean(option && option.getClientRects().length
            && win.getComputedStyle(option).visibility !== "hidden"),
        optionText: option ? option.textContent.trim() : "",
        rows: [...preRows, measureRow(win, "#tune #pages")]
    };
    frame.remove();
    return result;
}
"""


def script_json(value):
    return json.dumps(value, ensure_ascii=False).replace("<", r"\u003c")


@unittest.skipUnless(CHROME, "No Chromium-based browser installed")
class AutoPagesChromeTests(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.path = self.directory / "studio.html"

    def write_page(self, body, draft=None):
        head = "<script>try { localStorage.clear(); } catch {}</script>"
        if draft is not None:
            head += (
                "<script>localStorage.setItem("
                + script_json(DRAFT_KEY)
                + ", JSON.stringify("
                + script_json(draft)
                + "));</script>"
            )
        self.assertIn("<head>", HTML)
        self.assertIn("</body>", HTML)
        markup = HTML.replace("<head>", "<head>" + head, 1)
        script = (
            "<script>\n"
            "(async () => {\n"
            "function report(value) {\n"
            "  const output = document.createElement('pre');\n"
            "  output.id = '__measure_metrics__';\n"
            "  output.textContent = JSON.stringify(value);\n"
            "  document.body.appendChild(output);\n"
            "}\n"
            "try {\n"
            + COMMON
            + "\nconst result = await (async () => {\n"
            + body
            + "\n})();\n"
            "report(result);\n"
            "} catch (error) {\n"
            "report({__error: String(error), stack: error.stack});\n"
            "}\n"
            "})();\n"
            "</script>\n"
        )
        markup = markup.replace("</body>", script + "</body>", 1)
        self.path.write_text(markup, encoding="utf-8")

    def probe(self, body, draft=None):
        self.write_page(body, draft)
        result = _run_chrome_dom_probe(CHROME, self.path, 120)
        self.assertIsInstance(result, dict)
        self.assertNotIn("__error", result, result)
        return result

    def assert_fits(self, state):
        self.assertEqual(state["overflow"], "", state)
        self.assertFalse(state["over"], state)
        self.assertFalse(state["rescue"], state)

    def assert_auto(self, state):
        self.assertIs(state["auto"], True, state)
        self.assertEqual(state["bottom"], "true", state)
        self.assertEqual(state["option"], "true", state)
        self.assertEqual(
            state["current"],
            [{"value": state["count"], "pressed": "false"}],
            state,
        )
        self.assertGreaterEqual(state["count"], 1, state)
        self.assertLessEqual(state["count"], 8, state)

    def test_bottom_button_and_tuning_controls_stay_in_sync(self):
        result = self.probe(r"""
            openExample(1);
            const initial = snapshot();
            click("auto-pages");
            const automatic = snapshot();
            click("auto-pages");
            const locked = snapshot();
            document.querySelector('#pages button[value="auto"]').click();
            const fromPanel = snapshot();
            document.querySelector('#pages button[value="4"]').click();
            const four = snapshot();
            return {
                initial, automatic, locked, fromPanel, four,
                fourPressed: document.querySelector(
                    '#pages button[value="4"]'
                ).getAttribute("aria-pressed")
            };
        """)
        initial = result["initial"]
        self.assertIs(initial["auto"], False)
        self.assertEqual(initial["count"], 2)
        self.assertEqual(initial["bottom"], "false")
        self.assertEqual(initial["option"], "false")

        automatic = result["automatic"]
        self.assert_auto(automatic)
        self.assertEqual(automatic["count"], 2)
        self.assert_fits(automatic)
        self.assertRegex(
            automatic["pagesNote"],
            rf"自动匹配\s*{automatic['count']}\s*页\s*（[^）]+）",
        )
        locked = result["locked"]
        self.assertIs(locked["auto"], False)
        self.assertEqual(locked["count"], automatic["count"])
        self.assertEqual(locked["bottom"], "false")
        self.assertEqual(locked["option"], "false")
        self.assertEqual(locked["current"], [])
        self.assert_auto(result["fromPanel"])
        four = result["four"]
        self.assertIs(four["auto"], False)
        self.assertEqual(four["count"], 4)
        self.assertEqual(four["bottom"], "false")
        self.assertEqual(four["option"], "false")
        self.assertEqual(four["current"], [])
        self.assertEqual(result["fourPressed"], "true")

    def test_density_expands_and_contracts_automatic_pages(self):
        result = self.probe(r"""
            openAutoExample();
            const start = snapshot();
            click("preset-normal");
            const normal = snapshot();
            click("preset-dense");
            return {start, normal, dense: snapshot()};
        """)
        start = result["start"]
        normal = result["normal"]
        dense = result["dense"]
        for state in (start, normal, dense):
            self.assert_auto(state)
            self.assert_fits(state)
        self.assertEqual(start["count"], 2)
        self.assertGreater(normal["count"], 2)
        self.assertNotEqual(normal["densityNote"], start["densityNote"])
        self.assertRegex(
            normal["densityNote"],
            rf"(?:{normal['count']}\s*页|"
            rf"(?:增|加|多|\+)\s*{normal['count'] - 2}\s*页)",
        )
        self.assertEqual(dense["count"], 2)
        self.assertGreaterEqual(dense["font"], 4.2)
        self.assertRegex(
            dense["densityNote"],
            rf"省\s*{normal['count'] - dense['count']}\s*页",
        )

    def test_font_slider_reflows_without_leftover_blank_pages(self):
        result = self.probe(r"""
            openAutoExample();
            const start = snapshot();
            changeFont(5.8);
            const six = snapshot();
            changeFont(8.5);
            const large = snapshot();
            changeFont(4.5);
            const small = snapshot();
            const contents = renderedPages().map(
                page => page.innerText.replace(/\s/g, "")
            );
            return {start, six, large, small, contents};
        """)
        start = result["start"]
        self.assert_auto(start)
        self.assertEqual(start["count"], 2)
        self.assertAlmostEqual(start["font"], 4.35, delta=0.2)
        self.assert_fits(start)

        six = result["six"]
        self.assert_auto(six)
        self.assertIn(six["count"], (4, 5))
        self.assertAlmostEqual(six["font"], 5.8, places=2)
        self.assertIs(six["chosen"], True)
        self.assert_fits(six)

        large = result["large"]
        self.assert_auto(large)
        self.assertIn(large["count"], (7, 8))
        self.assertEqual(large["font"], 8.5)
        self.assertIs(large["chosen"], True)
        if large["overflow"] == "":
            self.assert_fits(large)
        else:
            self.assertIs(large["over"], True, large)
            self.assertRegex(large["statusText"], r"裁剪|裁切|截断|溢出|放不下|超出")

        small = result["small"]
        self.assert_auto(small)
        self.assertIn(small["count"], (2, 3))
        self.assertEqual(small["font"], 4.5)
        self.assertIs(small["chosen"], True)
        self.assert_fits(small)
        self.assertEqual(len(result["contents"]), small["count"])
        for index, content in enumerate(result["contents"], 1):
            with self.subTest(page=index):
                self.assertRegex(content, r"[\u4e00-\u9fffA-Za-z]{2,}")

    def test_new_paste_and_debounced_deletion(self):
        result = self.probe(r"""
            openExample(1);
            window.confirm = () => true;
            click("new-blank");
            const blank = snapshot();
            const blankText = byId("source").value;
            click("preset-normal");
            const shortText = note(1500);
            const longText = note(25000);
            const short = captureTimers(() => replaceByPaste(shortText));
            const shortLength = byId("source").value.length;
            const long = captureTimers(() => replaceByPaste(longText));
            const longLength = byId("source").value.length;
            const deletion = captureTimers(() => {
                const editor = byId("source");
                editor.value = shortText;
                editor.dispatchEvent(new InputEvent("input", {
                    bubbles: true,
                    inputType: "deleteContentBackward"
                }));
            });
            return {
                blank, blankText, short, shortLength, long, longLength, deletion
            };
        """)
        blank = result["blank"]
        self.assert_auto(blank)
        self.assertEqual(blank["count"], 1)
        self.assertEqual(result["blankText"], "")

        self.assertEqual(result["shortLength"], 1499)
        short = result["short"]["after"]
        self.assert_auto(short)
        self.assertEqual(short["count"], 1)
        self.assert_fits(short)

        self.assertEqual(result["longLength"], 25000)
        long_note = result["long"]["after"]
        self.assert_auto(long_note)
        self.assertGreater(long_note["count"], 1)
        self.assert_fits(long_note)

        deletion = result["deletion"]
        self.assertGreater(deletion["scheduled"], 0)
        self.assertEqual(deletion["before"]["count"], long_note["count"])
        self.assertFalse(deletion["before"]["over"], deletion)
        self.assertFalse(deletion["before"]["rescue"], deletion)
        self.assert_auto(deletion["after"])
        self.assertEqual(deletion["after"]["count"], 1)
        self.assert_fits(deletion["after"])

    def test_text_file_import_enables_automatic_matching(self):
        result = self.probe(r"""
            openExample(1);
            click("preset-normal");
            if (autoPages) click("auto-pages");
            const before = snapshot();
            window.confirm = () => true;
            const inputs = Array.from(
                document.querySelectorAll('input[type="file"]')
            );
            const input = inputs.find(element =>
                /(?:\.txt|\.md|text\/plain|text\/markdown)/i.test(element.accept)
            ) || inputs.find(element => !element.accept);
            if (!input) throw new Error("Missing text file import input");
            const text = note(25000);
            const files = new DataTransfer();
            files.items.add(new File(
                [text], "automatic-pages.txt", {type: "text/plain"}
            ));
            input.files = files.files;
            input.dispatchEvent(new Event("change", {bubbles: true}));
            const deadline = performance.now() + 10000;
            while (byId("source").value.trim() !== text.trim()
                    || !autoPages || pageCount <= 1 || overflow() !== "") {
                if (performance.now() >= deadline) {
                    throw new Error("Import did not settle: " + JSON.stringify({
                        length: byId("source").value.length,
                        state: snapshot()
                    }));
                }
                await new Promise(resolve => setTimeout(resolve, 25));
            }
            return {
                before,
                matches: byId("source").value.trim() === text.trim(),
                after: snapshot()
            };
        """)
        self.assertIs(result["before"]["auto"], False)
        self.assertIs(result["matches"], True)
        self.assert_auto(result["after"])
        self.assertGreater(result["after"]["count"], 1)
        self.assert_fits(result["after"])

    def test_manual_breaks_preserve_three_nonempty_pages(self):
        result = self.probe(r"""
            openExample(1);
            window.confirm = () => true;
            click("new-blank");
            const text = [
                "第一段独立内容甲", "===", "第二段独立内容乙",
                "===", "第三段独立内容丙"
            ].join("\n");
            const edit = captureTimers(() => replaceByPaste(text));
            return {
                state: edit.after,
                contents: renderedPages().map(
                    page => page.innerText.replace(/\s/g, "")
                )
            };
        """)
        state = result["state"]
        self.assert_auto(state)
        self.assertGreaterEqual(state["count"], 3)
        self.assert_fits(state)
        contents = result["contents"]
        self.assertEqual(len(contents), state["count"])
        markers = ("第一段独立内容甲", "第二段独立内容乙", "第三段独立内容丙")
        for index, marker in enumerate(markers):
            with self.subTest(page=index + 1):
                self.assertIn(marker, contents[index])
                self.assertNotIn("===", contents[index])
                for other in markers:
                    if other != marker:
                        self.assertNotIn(other, contents[index])

    def test_overflow_rescue_matches_best_pages_and_hides(self):
        result = self.probe(r"""
            openExample(1);
            changeFont(8.95);
            const before = snapshot();
            const button = rescueButton();
            if (!button) throw new Error("Missing visible automatic rescue action");
            button.click();
            return {
                before,
                after: snapshot(),
                contents: renderedPages().map(
                    page => page.innerText.replace(/\s/g, "")
                )
            };
        """)
        before = result["before"]
        self.assertIs(before["auto"], False)
        self.assertEqual(before["count"], 2)
        self.assertAlmostEqual(before["font"], 8.95, places=2)
        self.assertNotEqual(before["overflow"], "")
        self.assertIs(before["rescue"], True)
        after = result["after"]
        self.assert_auto(after)
        self.assert_fits(after)
        self.assertGreaterEqual(after["font"], 4.2)
        self.assertEqual(len(result["contents"]), after["count"])
        for index, content in enumerate(result["contents"], 1):
            with self.subTest(page=index):
                self.assertRegex(content, r"[\u4e00-\u9fffA-Za-z]{2,}")

    def test_draft_round_trip_preserves_auto_pages_and_chosen_font(self):
        saved = self.probe(
            r"""
            openAutoExample();
            changeFont(5.8);
            saveState();
            return {
                state: snapshot(),
                draft: JSON.parse(localStorage.getItem("""
            + script_json(DRAFT_KEY)
            + r"""))
            };
        """
        )
        state = saved["state"]
        draft = saved["draft"]
        self.assert_auto(state)
        self.assert_fits(state)
        self.assertIn(state["count"], (4, 5))
        self.assertAlmostEqual(state["font"], 5.8, places=2)
        self.assertIs(state["chosen"], True)
        self.assertIsInstance(draft, dict)
        self.assertIs(draft["autoPages"], True)
        self.assertIs(draft["fontChosen"], True)

        restored = self.probe("return snapshot();", draft)
        self.assert_auto(restored)
        self.assert_fits(restored)
        self.assertIs(restored["chosen"], True)
        self.assertEqual(restored["count"], state["count"])
        self.assertEqual(restored["font"], state["font"])

        legacy = dict(draft)
        del legacy["autoPages"]
        legacy.pop("fontChosen", None)
        old = self.probe("return snapshot();", legacy)
        self.assertIs(old["auto"], False)
        self.assertEqual(old["bottom"], "false")
        self.assertEqual(old["option"], "false")
        self.assertEqual(old["count"], state["count"])
        self.assertEqual(old["font"], state["font"])

    def test_toolbar_status_and_page_options_fit_both_viewports(self):
        frame_html = HTML.replace(
            "<head>",
            "<head><script>try { localStorage.clear(); } catch {}</script>",
            1,
        )
        result = self.probe(
            LAYOUT
            + "\nconst markup = "
            + script_json(frame_html)
            + r""";
            const layouts = [];
            for (const [width, height] of [[1024, 768], [1440, 900]]) {
                layouts.push(await layoutAt(width, height, markup));
            }
            return {layouts};
        """
        )
        self.assertEqual(len(result["layouts"]), 2)
        for layout, viewport in zip(
            result["layouts"], ([1024, 768], [1440, 900])
        ):
            with self.subTest(viewport=viewport):
                self.assertEqual(layout["viewport"], viewport)
                self.assertTrue(layout["bottom"], layout)
                self.assertTrue(layout["option"], layout)
                self.assertIn("自动", layout["optionText"])
                self.assertEqual(len(layout["rows"]), 3)
                for row in layout["rows"]:
                    with self.subTest(row=row["selector"]):
                        self.assertGreater(row["children"], 0, row)
                        self.assertEqual(row["violations"], [], row)

    def test_chrome_pdf_matches_automatic_page_count(self):
        body = r"""
            openAutoExample();
            changeFont(5.8);
            return snapshot();
        """
        state = self.probe(body)
        self.assert_auto(state)
        self.assert_fits(state)
        self.assertIn(state["count"], (4, 5))
        self.assertAlmostEqual(state["font"], 5.8, places=2)
        clean_path = self.directory / "clean_print.html"
        clean_html = HTML.replace(
            "<head>", "<head><script>try { localStorage.clear(); } catch {}</script>", 1
        ).replace(
            "</body>",
            "<script>openExample(1); document.getElementById('auto-pages').click(); font.value='5.8'; font.dispatchEvent(new Event('input', {bubbles:true}));</script></body>",
            1,
        )
        clean_path.write_text(clean_html, encoding="utf-8")
        pdf = self.directory / "automatic-pages.pdf"
        self.assertEqual(_run_chrome_pdf(CHROME, clean_path, pdf, 60), state["count"])

    def test_published_html_is_byte_identical(self):
        self.assertEqual(
            (ROOT / "studio.html").read_bytes(),
            (ROOT / "site" / "index.html").read_bytes(),
        )


if __name__ == "__main__":
    unittest.main()
