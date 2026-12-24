#!/usr/bin/env python3
"""Headless Chrome layout measurement and --auto-fit font solver (stdlib only).

Drives local Google Chrome to collect:
- real PDF page count (`--print-to-pdf`)
- real DOM per-column fill percentages and horizontal overflow elements (`--dump-dom`)
- binary-search `--auto-fit` solver over font sizes in [5.5, 9.0] step 0.25pt
"""
from __future__ import annotations

import argparse
from collections.abc import Callable
from html import unescape
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from html_audit import count_pdf_pages

DEFAULT_CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
FONT_PT_RE = re.compile(r"--font-pt:\s*([0-9]+(?:\.[0-9]+)?)pt")
DATA_PAGES_RE = re.compile(r'data-pages="(\d+)"')
METRICS_PRE_RE = re.compile(r'<pre id="__measure_metrics__">(.*?)</pre>', re.S)

PROBE_STYLE = """<style id="__measure_style__">
@media screen {
  body { margin: 0 !important; background: #fff !important; }
  .toolbar { display: none !important; }
  .paper {
    width: 196mm !important; min-height: auto !important;
    margin: 0 !important; padding: 0 !important; box-shadow: none !important;
  }
  main {
    width: 196mm !important;
    background-image: none !important;
  }
}
</style>"""

PROBE_SCRIPT = """<script id="__measure_script__">
(function() {
  function run() {
    const main = document.querySelector('main');
    if (!main) {
      const fail = document.createElement('pre');
      fail.id = '__measure_metrics__';
      fail.textContent = JSON.stringify({ error: 'missing <main>' });
      document.body.appendChild(fail);
      return;
    }
    const cs = getComputedStyle(main);
    const cols = parseInt(cs.getPropertyValue('--cols') || cs.columnCount || '3', 10) || 3;
    const gap = parseFloat(cs.columnGap) || (3 * 96 / 25.4);
    const mainRect = main.getBoundingClientRect();
    const colW = (mainRect.width - (cols - 1) * gap) / cols;
    const targetPages = Math.max(1, Number(main.dataset.pages || 1));
    const pageH = 283 * 96 / 25.4;
    const targetH = pageH * targetPages;
    const colBottom = new Array(cols).fill(mainRect.top);
    const hOverflow = [];
    const seen = new Set();

    if (main.clientWidth > 0 && main.scrollWidth > main.clientWidth + 1) {
      hOverflow.push({
        tag: 'main',
        cls: String(main.className || ''),
        reason: 'scrollWidth',
        scroll_width_px: Math.round(main.scrollWidth * 10) / 10,
        client_width_px: Math.round(main.clientWidth * 10) / 10,
        text: ''
      });
    }

    const els = main.querySelectorAll('*');
    for (const el of els) {
      const tag = el.tagName.toLowerCase();
      const ecs = getComputedStyle(el);
      const isSpanAll = ecs.columnSpan === 'all';

      if (el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 1 && ecs.display !== 'inline') {
        const text = (el.textContent || '').trim().slice(0, 48);
        const key = 'sw:' + tag + ':' + el.className + ':' + text;
        if (!seen.has(key)) {
          seen.add(key);
          hOverflow.push({
            tag,
            cls: String(el.className || ''),
            reason: 'scrollWidth',
            scroll_width_px: Math.round(el.scrollWidth * 10) / 10,
            client_width_px: Math.round(el.clientWidth * 10) / 10,
            text
          });
        }
      }

      if (isSpanAll) {
        const r = el.getBoundingClientRect();
        for (let c = 0; c < cols; c++) {
          colBottom[c] = Math.max(colBottom[c], r.bottom);
        }
        if (r.right > mainRect.right + 1.5 && r.width > 0) {
          const text = (el.textContent || '').trim().slice(0, 48);
          const key = 'span:' + tag + ':' + text;
          if (!seen.has(key)) {
            seen.add(key);
            hOverflow.push({
              tag,
              cls: String(el.className || ''),
              reason: 'containerRight',
              right_px: Math.round(r.right * 10) / 10,
              container_right_px: Math.round(mainRect.right * 10) / 10,
              text
            });
          }
        }
        continue;
      }

      const isMeasureTarget = el.children.length === 0 ||
        ['table', 'tr', 'pre', 'p', 'li', 'h2', 'h3', 'section', 'div'].includes(tag);
      if (!isMeasureTarget) continue;

      for (const r of el.getClientRects()) {
        if (r.width === 0 && r.height === 0) continue;
        const c = Math.max(0, Math.min(cols - 1, Math.floor((r.left - mainRect.left + 2) / (colW + gap))));
        const colLeft = mainRect.left + c * (colW + gap);
        const colRight = colLeft + colW;
        if (r.bottom > colBottom[c]) colBottom[c] = r.bottom;
        if (r.right > colRight + 1.5 && r.left >= colLeft - 2.5 && r.width > 0) {
          const text = (el.textContent || '').trim().slice(0, 48);
          const key = 'cr:' + tag + ':' + c + ':' + text;
          if (!seen.has(key)) {
            seen.add(key);
            hOverflow.push({
              tag,
              cls: String(el.className || ''),
              reason: 'columnRight',
              col: c + 1,
              right_px: Math.round(r.right * 10) / 10,
              col_right_px: Math.round(colRight * 10) / 10,
              text
            });
          }
        }
      }
    }

    const payload = {
      cols,
      main_width_px: Math.round(mainRect.width * 10) / 10,
      main_height_px: Math.round(mainRect.height * 10) / 10,
      target_height_px: Math.round(targetH * 10) / 10,
      page_utilization_pct: Math.round((mainRect.height / targetH) * 1000) / 10,
      column_fill_pct: colBottom.map(b => Math.round(((b - mainRect.top) / targetH) * 1000) / 10),
      column_fill_mode: targetPages === 1 ? 'dom_single_page_columns' : 'dom_balanced_total_ratio',
      horizontal_overflow_elements: hOverflow
    };
    const out = document.createElement('pre');
    out.id = '__measure_metrics__';
    out.textContent = JSON.stringify(payload);
    document.body.appendChild(out);
  }
  if (document.fonts && document.fonts.ready) {
    document.fonts.ready.then(run);
  } else {
    run();
  }
})();
</script>"""


def resolve_chrome(chrome_bin: Path | str | None = None) -> Path:
    """Find a local Chromium-based browser, preferring user-supplied paths."""
    for raw in (chrome_bin, os.environ.get("CHROME_BIN")):
        if raw:
            path = Path(raw).expanduser()
            if path.is_file():
                return path.resolve()
            found = shutil.which(str(raw))
            if found:
                return Path(found)

    candidates = [DEFAULT_CHROME]
    for name in ("Microsoft Edge", "Brave Browser", "Chromium"):
        candidates.append(Path("/Applications") / f"{name}.app/Contents/MacOS/{name}")
    commands = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                "microsoft-edge", "microsoft-edge-stable", "brave-browser")
    candidates.extend(Path("/usr/bin") / name for name in commands)
    candidates.extend((Path("/snap/bin/chromium"), Path("/opt/google/chrome/chrome")))
    for root in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                 os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                 os.environ.get("LOCALAPPDATA")):
        if root:
            candidates.extend(Path(root) / name for name in (
                "Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe",
                "BraveSoftware/Brave-Browser/Application/brave.exe", "Chromium/Application/chrome.exe",
            ))
    for path in candidates:
        if path.is_file():
            return path
    for name in (*commands, "chrome", "msedge", "brave", "chrome.exe", "msedge.exe", "brave.exe"):
        found = shutil.which(name)
        if found:
            return Path(found)
    raise FileNotFoundError("未找到浏览器，请安装 Chrome、Edge、Chromium 或 Brave，"
                            "或将环境变量 CHROME_BIN 设为浏览器可执行文件的完整路径。")


def _inject_probe(html_text: str) -> str:
    if "</head>" not in html_text or "</body>" not in html_text:
        raise ValueError("HTML 缺少 </head> 或 </body>，无法注入版面测量探针")
    probed = html_text.replace("</head>", PROBE_STYLE + "\n</head>", 1)
    return probed.replace("</body>", PROBE_SCRIPT + "\n</body>", 1)


def _extract_html_meta(html_text: str) -> tuple[float | None, int | None]:
    font_match = FONT_PT_RE.search(html_text)
    pages_match = DATA_PAGES_RE.search(html_text)
    font_pt = float(font_match.group(1)) if font_match else None
    target_pages = int(pages_match.group(1)) if pages_match else None
    return font_pt, target_pages


def _run_chrome_pdf(chrome: Path, html_path: Path, pdf_path: Path, timeout_sec: int) -> int:
    proc = subprocess.run(
        [
            str(chrome),
            "--headless=new",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={pdf_path}",
            html_path.as_uri(),
        ],
        capture_output=True,
        text=True,
        timeout=timeout_sec,
    )
    if proc.returncode != 0 or not pdf_path.is_file():
        raise RuntimeError(f"Chrome PDF 导出失败（exit={proc.returncode}）：{proc.stderr.strip()[-400:]}")
    pages = count_pdf_pages(pdf_path)
    if pages <= 0:
        raise RuntimeError("PDF 页数解析为 0，导出结果可能无效")
    return pages


def _run_chrome_dom_probe(chrome: Path, probe_html_path: Path, timeout_sec: int) -> dict:
    proc = subprocess.run(
        [
            str(chrome),
            "--headless=new",
            "--disable-gpu",
            "--window-size=900,1400",
            "--virtual-time-budget=3000",
            "--dump-dom",
            probe_html_path.as_uri(),
        ],
        capture_output=True,
        text=True,
        timeout=timeout_sec,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Chrome DOM 测量失败（exit={proc.returncode}）：{proc.stderr.strip()[-400:]}")
    match = METRICS_PRE_RE.search(proc.stdout)
    if not match:
        raise RuntimeError("DOM 测量输出中未找到 #__measure_metrics__ 数据块")
    data = json.loads(unescape(match.group(1)))
    if "error" in data:
        raise RuntimeError(f"DOM 测量脚本报错：{data['error']}")
    return data


def build_metrics(
    *,
    font_pt: float,
    target_pages: int,
    actual_pdf_pages: int,
    dom_data: dict,
    chrome_binary: str | None = None,
) -> dict:
    """Assemble standardized metrics.json payload from real PDF and DOM results."""
    h_overflow = list(dom_data.get("horizontal_overflow_elements", []))
    overflow = (actual_pdf_pages > target_pages) or (len(h_overflow) > 0)
    metrics = {
        "font_pt": round(float(font_pt), 4),
        "target_pages": int(target_pages),
        "actual_pdf_pages": int(actual_pdf_pages),
        "overflow": bool(overflow),
        "column_fill_pct": dom_data.get("column_fill_pct", []),
        "column_fill_mode": dom_data.get("column_fill_mode", "dom_single_page_columns"),
        "page_utilization_pct": dom_data.get("page_utilization_pct"),
        "horizontal_overflow_count": len(h_overflow),
        "horizontal_overflow_elements": h_overflow,
        "cols": dom_data.get("cols"),
        "main_width_px": dom_data.get("main_width_px"),
        "main_height_px": dom_data.get("main_height_px"),
        "target_height_px": dom_data.get("target_height_px"),
    }
    if chrome_binary is not None:
        metrics["chrome_binary"] = chrome_binary
    return metrics


def measure_html(
    html_text: str,
    *,
    target_pages: int | None = None,
    font_pt: float | None = None,
    chrome_bin: Path | str | None = None,
    timeout_sec: int = 30,
) -> dict:
    """Render HTML via headless Chrome to measure PDF page count, column fill & overflow."""
    chrome = resolve_chrome(chrome_bin)
    meta_font, meta_pages = _extract_html_meta(html_text)
    resolved_pages = target_pages if target_pages is not None else (meta_pages or 1)
    resolved_font = font_pt if font_pt is not None else (meta_font if meta_font is not None else 6.5)

    # Keep probe data-pages synchronized if caller overrides target_pages.
    adjusted_html = DATA_PAGES_RE.sub(f'data-pages="{resolved_pages}"', html_text, count=1)

    with tempfile.TemporaryDirectory(prefix="a4_measure_") as tmp_dir:
        tmp = Path(tmp_dir)
        sheet_path = tmp / "sheet.html"
        probe_path = tmp / "probe.html"
        pdf_path = tmp / "sheet.pdf"
        sheet_path.write_text(adjusted_html, encoding="utf-8")
        probe_path.write_text(_inject_probe(adjusted_html), encoding="utf-8")

        actual_pdf_pages = _run_chrome_pdf(chrome, sheet_path, pdf_path, timeout_sec)
        dom_data = _run_chrome_dom_probe(chrome, probe_path, timeout_sec)

    return build_metrics(
        font_pt=resolved_font,
        target_pages=resolved_pages,
        actual_pdf_pages=actual_pdf_pages,
        dom_data=dom_data,
        chrome_binary=str(chrome),
    )


def build_font_candidates(min_pt: float = 5.5, max_pt: float = 9.0, step_pt: float = 0.25) -> list[float]:
    if step_pt <= 0 or min_pt <= 0 or max_pt < min_pt:
        raise ValueError("无效的字号搜索区间")
    values: list[float] = []
    idx = 0
    while True:
        val = round(min_pt + idx * step_pt, 4)
        if val > max_pt + 1e-9:
            break
        values.append(val)
        idx += 1
    if not values:
        raise ValueError("字号候选集为空")
    return values


def auto_fit_font(
    measure_fn: Callable[[float], dict],
    *,
    min_pt: float = 5.5,
    max_pt: float = 9.0,
    step_pt: float = 0.25,
    max_passes: int = 6,
) -> tuple[float, dict]:
    """Binary search the largest font_pt in [min_pt, max_pt] with overflow == False.

    Returns (chosen_font_pt, metrics_with_auto_fit_summary).
    When even the smallest tested candidate overflows, returns the smallest candidate
    with auto_fit.fitted == False and its real measured metrics.
    """
    if max_passes < 1:
        raise ValueError("max_passes 必须 >= 1")
    candidates = build_font_candidates(min_pt, max_pt, step_pt)
    lo, hi = 0, len(candidates) - 1
    passes = 0
    best_pt: float | None = None
    best_metrics: dict | None = None
    smallest_tested: tuple[float, dict] | None = None
    history: list[dict] = []

    while lo <= hi and passes < max_passes:
        mid = (lo + hi) // 2
        pt = candidates[mid]
        m = measure_fn(pt)
        passes += 1
        history.append({
            "font_pt": pt,
            "actual_pdf_pages": m.get("actual_pdf_pages"),
            "overflow": bool(m.get("overflow")),
            "horizontal_overflow_count": int(m.get("horizontal_overflow_count", len(m.get("horizontal_overflow_elements", [])))),
        })
        if smallest_tested is None or pt < smallest_tested[0]:
            smallest_tested = (pt, m)
        if not m.get("overflow"):
            best_pt = pt
            best_metrics = m
            lo = mid + 1
        else:
            hi = mid - 1

    if best_pt is not None and best_metrics is not None:
        chosen_pt = best_pt
        final_metrics = dict(best_metrics)
        fitted = True
    else:
        assert smallest_tested is not None
        chosen_pt, base_m = smallest_tested
        final_metrics = dict(base_m)
        fitted = False

    final_metrics["font_pt"] = chosen_pt
    final_metrics["auto_fit"] = {
        "fitted": fitted,
        "chosen_font_pt": chosen_pt,
        "min_pt": min_pt,
        "max_pt": max_pt,
        "step_pt": step_pt,
        "max_passes": max_passes,
        "passes_used": passes,
        "history": history,
    }
    return chosen_pt, final_metrics


def auto_fit_html(
    render_fn: Callable[[float], str],
    *,
    target_pages: int,
    min_pt: float = 5.5,
    max_pt: float = 9.0,
    step_pt: float = 0.25,
    max_passes: int = 6,
    chrome_bin: Path | str | None = None,
    timeout_sec: int = 30,
) -> tuple[float, str, dict]:
    """Run Chrome-backed --auto-fit and return (chosen_font_pt, html_text, metrics)."""
    rendered_cache: dict[float, str] = {}

    def _measure_one(pt: float) -> dict:
        html_text = render_fn(pt)
        rendered_cache[pt] = html_text
        return measure_html(
            html_text,
            target_pages=target_pages,
            font_pt=pt,
            chrome_bin=chrome_bin,
            timeout_sec=timeout_sec,
        )

    chosen_pt, metrics = auto_fit_font(
        _measure_one,
        min_pt=min_pt,
        max_pt=max_pt,
        step_pt=step_pt,
        max_passes=max_passes,
    )
    return chosen_pt, rendered_cache[chosen_pt], metrics


def format_metrics_summary(metrics: dict, metrics_path: Path | None = None) -> str:
    cols_str = "/".join(f"{v:.1f}%" for v in metrics.get("column_fill_pct", [])) or "N/A"
    status = "OVERFLOW" if metrics["overflow"] else "OK"
    fit_part = ""
    if "auto_fit" in metrics:
        af = metrics["auto_fit"]
        fit_tag = "fitted" if af["fitted"] else "min-overflow"
        fit_part = f" · auto-fit={fit_tag}({af['passes_used']}/{af['max_passes']})"
    out_part = f" · metrics={metrics_path}" if metrics_path else ""
    return (
        f"[{status}] font={metrics['font_pt']:g}pt · "
        f"PDF {metrics['actual_pdf_pages']}/{metrics['target_pages']} 页 · "
        f"栏占 {cols_str} · 横溢 {metrics['horizontal_overflow_count']}{fit_part}{out_part}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="用本地无头 Chrome 实测 A4 HTML 页数、栏占用与横向溢出")
    parser.add_argument("html", type=Path, help="待测 HTML 文件路径")
    parser.add_argument("--pages", type=int, choices=(1, 2, 4), default=None, help="覆盖目标页数")
    parser.add_argument("--out", type=Path, default=None, help="输出 metrics.json 路径")
    parser.add_argument("--chrome", type=Path, default=None, help="指定 Chrome 可执行文件路径")
    parser.add_argument("--timeout", type=int, default=30, help="单次 Chrome 超时秒数")
    args = parser.parse_args(argv)

    html_text = args.html.read_text(encoding="utf-8")
    metrics = measure_html(
        html_text,
        target_pages=args.pages,
        chrome_bin=args.chrome,
        timeout_sec=args.timeout,
    )
    payload = json.dumps(metrics, ensure_ascii=False, indent=2)
    if args.out is not None:
        args.out.write_text(payload + "\n", encoding="utf-8")
        print(format_metrics_summary(metrics, args.out))
    else:
        print(payload)
    return 0 if not metrics["overflow"] else 1


if __name__ == "__main__":
    sys.exit(main())
