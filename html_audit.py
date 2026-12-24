#!/usr/bin/env python3
"""A4 速查表 HTML/PDF 机械门禁校验器（纯 stdlib，零外部依赖）。

吸收 guizang-ppt-skill validate-swiss-deck.mjs 与考场打印门禁思想：
- 检查离线自包含（禁外部 URL/CDN/link/script src/@import）
- 检查打印 CSS 契约（@page、@media print、tabular-nums、防断卡）
- 检查字号可读底线（>= 5.2pt）
- 检查 SVG 内嵌 <text>（强制可见文字落在 HTML 层确保激光打印锐利）
- 检查微图分支、步骤、消息与箭头，提示单栏长串溢出风险
- 检查可见正文/公式中的原始 LaTeX 泄漏（如 \\%、\\&、未剥离的 $...$）
- 可选校验已导出 PDF 的真实页数是否超过 HTML data-pages 目标页数
"""
from __future__ import annotations

import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

from math_render import NAMESPACE

RAW_LATEX_FAIL = re.compile(r"\\[%&#]|(?<!\\)\$[^$\n]+\$|\\\(.+?\\\)")
RAW_LATEX_CMD_WARN = re.compile(r"\\[A-Za-z]{2,}\b")
EXTERNAL_URL_RE = re.compile(r"https?://|<link\b|<script\s+src|@import\b", re.I)
FONT_PT_RE = re.compile(r"--font-pt:\s*([0-9]+(?:\.[0-9]+)?)pt")
COLS_RE = re.compile(r"--cols:\s*([234])\b")
DATA_PAGES_RE = re.compile(r'data-pages="(\d+)"')
PDF_PAGE_RE = re.compile(rb"/Type\s*/Page(?!s)\b")


def diagram_error(kind, rows):
    if kind == "dg-fork":
        if len(rows) != 3 or len(rows[0]) != 1:
            return "缺少问题或未保留两个分支"
        if any(len(row) != 3 or row[1] != "→" for row in rows[1:]):
            return "空分支或缺失箭头 →"
    elif kind == "dg-flow":
        if not 2 <= len(rows) <= 4 or len(rows[0]) != 1:
            return "流程应有 2 至 4 步"
        if any(len(row) != 2 or row[0] != "→" for row in rows[1:]):
            return "空步骤或缺失箭头 →"
    else:
        if len(rows) < 2 or len(rows[0]) != 2:
            return "缺少参与方或消息"
        if any(len(row) != 3 or (row[0], row[2]) not in (("●", "→"), ("←", "●")) for row in rows[1:]):
            return "空消息、缺失箭头或收发方向错误"
    if any(not field.strip() for row in rows for field in row):
        return "存在空分支、空步骤或空标签/消息"


class _DocInspector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.svg_text_count = 0
        self.visible_chunks = []
        self.print_chunks = []
        self.diagram = None
        self.diagram_failures = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        self.stack.append(tag)
        if tag == "text" and "svg" in self.stack:
            self.svg_text_count += 1
        # 行内标记不会给长串提供断点，独立块和微图字段之间才分隔。
        if tag not in ("strong", "em", "code", "b", "span", "sub", "sup"):
            self.print_chunks.append(" ")
        if not self.diagram:
            for name in (dict(attrs).get("class") or "").split():
                if name in ("dg-fork", "dg-flow", "dg-exchange"):
                    self.diagram = name
                    self.depth = len(self.stack)
                    self.rows = []
                    break
        elif len(self.stack) == self.depth + 1:
            self.rows.append([])
        elif len(self.stack) == self.depth + 2:
            self.rows[-1].append("")
            self.print_chunks.append(" ")

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in self.stack:
            while self.stack and self.stack[-1] != tag:
                self.stack.pop()
            if self.stack:
                self.stack.pop()
            if self.diagram and len(self.stack) < self.depth:
                if error := diagram_error(self.diagram, self.rows):
                    self.diagram_failures.append(f".{self.diagram} {error}")
                self.diagram = None

    def handle_data(self, data):
        if any(t in self.stack for t in ("style", "script", "title")):
            return
        # 微图的两层子元素分别是行和字段。行内公式、强调与代码仍属于同一字段。
        if self.diagram and len(self.stack) >= self.depth + 2:
            self.rows[-1][-1] += data
        self.print_chunks.append(data)
        if data.strip() and "code" not in self.stack and "pre" not in self.stack:
            self.visible_chunks.append(data)


def count_pdf_pages(pdf_path: Path) -> int:
    raw = pdf_path.read_bytes()
    if not raw.startswith(b"%PDF-"):
        raise ValueError("不是有效的 PDF 文件")
    # 兼容常见 Chromium / PDFKit 生成的 /Type /Page 对象统计
    return len(PDF_PAGE_RE.findall(raw))


def audit_html(html_text: str, pdf_path: Path | None = None) -> dict:
    failures = []
    warnings = []

    # 1. 剥离 <pre>/<code> 块后再检外部依赖，避免代码示例误报
    scrubbed = re.sub(r"<pre>.*?</pre>|<code>.*?</code>", "", html_text, flags=re.S | re.I)
    # The MathML namespace identifies the vocabulary, not a resource to fetch.
    scrubbed = scrubbed.replace(f'<math xmlns="{NAMESPACE}"', '<math')
    if EXTERNAL_URL_RE.search(scrubbed):
        failures.append("检测到外部网络依赖（http(s) / <link> / <script src> / @import），违反离线自包含契约")

    # 2. 打印 CSS 契约
    required_css = {
        "@page": "@page",
        "@media print": "@media print",
        "tabular-nums": "tabular-nums",
        "column-break-avoid": "-webkit-column-break-inside: avoid",
    }
    for label, token in required_css.items():
        if token not in html_text:
            failures.append(f"缺少打印排版契约：{label}（{token}）")

    # 3. 字号下限
    font_match = FONT_PT_RE.search(html_text)
    font_pt = float(font_match.group(1)) if font_match else None
    if font_pt is not None and font_pt < 5.2:
        failures.append(f"正文字号 {font_pt}pt 低于考场可读底线 5.2pt")

    # 4. DOM 结构与可见文本扫描
    inspector = _DocInspector()
    inspector.feed(html_text)
    failures.extend(inspector.diagram_failures)
    if inspector.diagram:
        failures.append(f".{inspector.diagram} 微图未闭合")
    if inspector.svg_text_count > 0:
        failures.append(f"检测到 {inspector.svg_text_count} 处 SVG 内嵌 <text>，请改为 HTML 文字层以保证清晰打印")

    # 按 A4 版心与栏距估算连续西文串宽度，中文正常换行不计入。
    cols_match = COLS_RE.search(html_text)
    cols = int(cols_match[1]) if cols_match else 3
    width_pt = (196 - (cols - 1) * 3) * 72 / 25.4 / cols
    tokens = re.findall(r"[!-~\u00c0-\u024f\u0370-\u052f]+", "".join(inspector.print_chunks))
    longest = max(tokens, key=len, default="")
    if len(longest) * .56 * (font_pt or 6.5) > width_pt:
        warnings.append(f"超长不可断行字符串（{len(longest)} 字符，如 {longest[:24]}…），建议拆行以防单栏横向溢出")

    visible = "\n".join(inspector.visible_chunks)
    raw_leaks = RAW_LATEX_FAIL.findall(visible)
    if raw_leaks:
        sample = ", ".join(raw_leaks[:4])
        failures.append(f"可见正文存在未转换的原始 LaTeX 符号/定界符泄漏（{len(raw_leaks)} 处，如 {sample}）")

    cmd_warns = RAW_LATEX_CMD_WARN.findall(visible)
    if cmd_warns:
        sample = ", ".join(sorted(set(cmd_warns))[:6])
        warnings.append(f"可见数学区存在未转 Unicode 的 LaTeX 命令（如 {sample}），建议改用 Unicode 符号提升考场可读性")

    # 5. 可选 PDF 实测页数对比
    pages_match = DATA_PAGES_RE.search(html_text)
    target_pages = int(pages_match.group(1)) if pages_match else None
    pdf_pages = None
    if pdf_path is not None:
        pdf_pages = count_pdf_pages(pdf_path)
        if pdf_pages == 0:
            failures.append("PDF 页数解析为 0，文件可能损坏或对象流已压缩")
        elif target_pages is not None and pdf_pages > target_pages:
            failures.append(f"PDF 实测 {pdf_pages} 页，超出目标 {target_pages} 页（超页溢出）")

    return {
        "ok": len(failures) == 0,
        "font_pt": font_pt,
        "target_pages": target_pages,
        "pdf_pages": pdf_pages,
        "svg_text_count": inspector.svg_text_count,
        "failures": failures,
        "warnings": warnings,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="校验 A4 速查表 HTML/PDF 打印门禁")
    parser.add_argument("html", type=Path, help="待检 HTML 文件路径")
    parser.add_argument("--pdf", type=Path, help="可选：对应的已渲染 PDF 路径，核验真实页数")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出")
    args = parser.parse_args(argv)

    result = audit_html(args.html.read_text(encoding="utf-8"), pdf_path=args.pdf)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        status = "PASS" if result["ok"] else "FAIL"
        pdf_part = f" · PDF {result['pdf_pages']}/{result['target_pages']} 页" if result["pdf_pages"] is not None else ""
        print(f"[{status}] {args.html.name} · font={result['font_pt']}pt{pdf_part}")
        for f in result["failures"]:
            print(f"  FAIL: {f}")
        for w in result["warnings"]:
            print(f"  WARN: {w}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
