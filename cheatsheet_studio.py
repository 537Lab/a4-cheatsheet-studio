"""Parse exam Markdown, estimate printed space and export a standalone A4 sheet."""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from math_render import INLINE_TOKEN
from measure_layout import auto_fit_html, format_metrics_summary, measure_html
from renderer import THEMES, VERBATIM, render_html


@dataclass
class Block:
    kind: str
    text: str = ""
    children: list[Block] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)
    start: int = 1


CARD = re.compile(r":::(route|formula|trap)(?:\s+(.+))?")
DIAGRAM = re.compile(r":::(fork|flow|exchange|seq)")
HEADING = re.compile(r"(#{1,3})\s+(.+)")
ITEM = re.compile(r"(?:[-+*]|(\d+)[.)])\s+(.+)")
FENCE = re.compile(r"(`{3,}|~{3,}).*")
DIVIDER = re.compile(r":?-+:?")
CELL_TOKEN = re.compile(VERBATIM + r"|\\\||\|")
MATH_CELL_TOKEN = re.compile(INLINE_TOKEN.pattern + r"|\\\||\|")


def cells(line: str, token=CELL_TOKEN) -> list[str]:
    line = line.strip().removeprefix("|")
    result = []
    parts = []
    start = 0
    for match in token.finditer(line):
        parts.append(line[start:match.start()])
        if match[0] == "|":
            result.append("".join(parts).strip())
            parts.clear()
        else:
            parts.append("|" if match[0] == r"\|" else match[0])
        start = match.end()
    if parts or start < len(line):
        parts.append(line[start:])
        result.append("".join(parts).strip())
    return result


def parse_diagram(kind: str, lines: list[str], start: int) -> Block:
    body = [line.strip() for line in lines if line.strip()]
    error = f"第 {start} 行 :::{kind} "
    if kind == "fork":
        branches = [[s.strip() for s in line.split("=>")] for line in body[1:]]
        if len(branches) != 2 or any(len(pair) != 2 or not all(pair) for pair in branches):
            raise ValueError(error + "需要一个问题和两行「条件 => 结果」")
        return Block(kind, body[0], rows=branches)
    if kind == "flow":
        steps = [s.strip() for s in " ".join(body).split("->")]
        if not 2 <= len(steps) <= 4 or not all(steps):
            raise ValueError(error + "需要用 -> 分隔 2 至 4 个非空步骤")
        return Block(kind, rows=[steps])

    if len(body) < 2:
        raise ValueError(error + "需要双方名称和至少一条消息")
    peers = [s.strip() for s in body[0].split("<->")]
    if len(peers) != 2 or not all(peers):
        raise ValueError(error + "首行应为「A <-> B」")
    messages = [[line[:2], line[2:].strip()] for line in body[1:]]
    if any(direction not in ("->", "<-") or not msg for direction, msg in messages):
        raise ValueError(error + "消息应为「-> 消息」或「<- 消息」")
    return Block("exchange", rows=[peers, *messages])


def parse_markdown(source: str, math_mode="off") -> list[Block]:
    lines = source.splitlines()
    pos = 0
    cell_token = MATH_CELL_TOKEN if math_mode == "on" else CELL_TOKEN

    def table_start() -> bool:
        if pos + 1 >= len(lines) or "|" not in lines[pos] or "|" not in lines[pos + 1]:
            return False
        rule = cells(lines[pos + 1], cell_token)
        return bool(rule) and all(DIVIDER.fullmatch(c) for c in rule) and len(rule) == len(cells(lines[pos], cell_token))

    def section(opened: int = 0) -> list[Block]:
        nonlocal pos
        blocks = []
        while pos < len(lines):
            line = lines[pos].strip()
            if not line:
                pos += 1
            elif line == ":::":
                if not opened:
                    raise ValueError(f"第 {pos + 1} 行多出 :::")
                pos += 1
                return blocks
            elif card := CARD.fullmatch(line):
                pos += 1
                blocks.append(Block(card[1], card[2] or "", children=section(pos)))
            elif diagram := DIAGRAM.fullmatch(line):
                pos += 1
                start = pos
                while pos < len(lines) and lines[pos].strip() != ":::":
                    pos += 1
                if pos == len(lines):
                    raise ValueError(f"第 {start} 行 :::{diagram[1]} 未闭合")
                blocks.append(parse_diagram(diagram[1], lines[start:pos], start))
                pos += 1
            elif fence := FENCE.fullmatch(line):
                marker = fence[1]
                pos += 1
                start = pos
                while pos < len(lines):
                    end = lines[pos].strip()
                    if end.startswith(marker) and not end.strip(marker[0]):
                        break
                    pos += 1
                else:
                    raise ValueError(f"第 {start} 行代码围栏未闭合")
                blocks.append(Block("code", "\n".join(lines[start:pos])))
                pos += 1
            elif line.startswith(("$$", r"\[")):
                if math_mode == "on" and (match := INLINE_TOKEN.match(line)) and match.end() < len(line):
                    blocks.append(Block("p", line))
                    pos += 1
                    continue
                close = "$$" if line.startswith("$$") else r"\]"
                start = pos
                while not (lines[pos].rstrip().endswith(close) and (pos > start or len(line) > 2)):
                    pos += 1
                    if pos == len(lines):
                        raise ValueError(f"第 {start + 1} 行数学块未闭合")
                pos += 1
                blocks.append(Block("math", "\n".join(lines[start:pos])))
            elif heading := HEADING.fullmatch(line):
                blocks.append(Block(f"h{len(heading[1])}", heading[2]))
                pos += 1
            elif item := ITEM.fullmatch(line):
                ordered = item[1] is not None
                block = Block("ol" if ordered else "ul", start=int(item[1] or 1))
                while pos < len(lines):
                    item = ITEM.fullmatch(lines[pos].strip())
                    if not item or (item[1] is not None) != ordered:
                        break
                    block.children.append(Block("li", item[2]))
                    pos += 1
                blocks.append(block)
            elif table_start():
                rows = [cells(line, cell_token)]
                pos += 2
                while pos < len(lines) and "|" in lines[pos] and not lines[pos].lstrip().startswith(":::"):
                    row = cells(lines[pos], cell_token)
                    if len(row) != len(rows[0]):
                        break
                    rows.append(row)
                    pos += 1
                blocks.append(Block("table", rows=rows))
            else:
                words = [line]
                pos += 1
                while pos < len(lines):
                    following = lines[pos].strip()
                    if (not following or following.startswith((":::", "$$", r"\["))
                            or HEADING.fullmatch(following) or FENCE.fullmatch(following)
                            or ITEM.fullmatch(following) or table_start()):
                        break
                    words.append(following)
                    pos += 1
                blocks.append(Block("p", " ".join(words)))
        if opened:
            raise ValueError(f"第 {opened} 行考场卡未闭合")
        return blocks

    return section()


PT_PER_MM = 72 / 25.4
CONDITION = re.compile(
    r"前提|(?<!无)条件(?!概率|分布|期望|熵|独立)|适用|假设|仅当|"
    r"\b(?:assumptions?|conditions?|requires?|valid if|applies when)\b", re.I
)


def has_condition(block: Block) -> bool:
    for child in block.children:
        if child.kind in ("math", "code"):
            continue
        if child.kind == "table":
            for i, title in enumerate(child.rows[0]):
                if CONDITION.search(title) and any(row[i] for row in child.rows[1:]):
                    return True
            texts = [" ".join(row) for row in child.rows[1:]]
        else:
            texts = [child.text]
        for text in texts:
            if CONDITION.search(re.sub(VERBATIM, "", text)) and CONDITION.sub("", text).strip("*_ ：:"):
                return True
        if has_condition(child):
            return True
    return False


def height_em(block: Block, width: float) -> float:
    """Approximate wrapped height in body em, including local padding and margins."""
    def line_count(text: str, space: float, mono: bool = False) -> int:
        total = 0
        narrow = .62 if mono else .56
        for line in text.expandtabs(4).split("\n"):
            units = sum(1 if unicodedata.east_asian_width(c) in "WF" else narrow for c in line)
            total += max(1, math.ceil(units / max(1, space)))
        return total

    kind = block.kind
    if kind == "fork":
        space = (width - 2.5) / 3
        return 1.4 + 1.2 * (line_count(block.text, width - 1) + sum(
            max(line_count(label, space), line_count(result, 2 * space)) for label, result in block.rows
        ))
    if kind == "flow":
        return .5 + 1.8 * line_count("  →  ".join(block.rows[0]), width - 1)
    if kind == "exchange":
        peers, *messages = block.rows
        header = max(line_count(peer, (width - 1) / 2) for peer in peers)
        return .9 + 1.2 * header + sum(.2 + 1.2 * line_count(msg, width - 4) for _, msg in messages)
    if kind == "table":
        space = width / len(block.rows[0]) - .6
        return .3 + sum(.35 + 1.2 * max(line_count(c, space) for c in row) for row in block.rows)
    if kind in ("ol", "ul"):
        return .35 + sum(height_em(b, width - 1.45) for b in block.children)
    if kind in ("route", "formula", "trap"):
        inner = width - 1.2
        prefix = {"route": "题型 ", "formula": "公式 ", "trap": "! 注意 "}[kind]
        return (1.35 + 1.13 * line_count(prefix + block.text, inner)
                + sum(height_em(b, inner) for b in block.children))
    scale = {"h1": 1.48, "h2": 1.22, "h3": 1.08, "math": 1.04}.get(kind, 1)
    gap = 0 if kind == "li" else .35
    return gap + 1.2 * scale * line_count(block.text, width / scale, mono=(kind == "code"))


def audit(blocks: list[Block], cols=3, pages=1, font_pt=6.5, unsupported_math=None) -> dict:
    # A4 portrait (210x297mm) minus 7mm safe laser margin on all sides -> 196x283mm
    width = (196 - (cols - 1) * 3) * PT_PER_MM / (cols * font_pt)
    height = 283 * PT_PER_MM / font_pt
    used = 0
    warnings = []
    if font_pt < 5.2:
        warnings.append(f"字号 {font_pt:g}pt 小于 5.2pt，激光打印可能糊字。")

    def check_formulas(items):
        for block in items:
            if block.kind == "formula" and not has_condition(block):
                warnings.append(f"裸公式「{block.text or '无标题'}」缺少前提、条件或适用范围说明。")
            check_formulas(block.children)

    check_formulas(blocks)
    for block in blocks:
        size = height_em(block, width)
        if block.kind == "h1":
            # column-span: all consumes full-width height across all columns
            used += size * cols
            continue
        if block.kind in ("formula", "trap", "route", "fork", "flow", "exchange"):
            if size > height:
                label = {"formula": "公式卡", "trap": "警示卡", "route": "路由卡"}.get(block.kind, "微图")
                warnings.append(f"{label}「{block.text}」高于整栏，请拆分以免跨页。")
            elif used % height + size > height:
                used += height - used % height
        used += size

    estimated = used / (cols * height)
    ratio = estimated / pages
    excess = max(0, (ratio - 1) * 100)
    if excess:
        warnings.append(f"超页：比目标容量超出 {excess:.2f}%，建议精简现有内容约 "
                        f"{100 * (1 - 1 / ratio):.1f}%，优先合并重复定义、缩短表格与代码。")
    if unsupported_math:
        warnings.append(f"unsupported_math：{len(unsupported_math)} 条公式无法排版，已保留完整原文。")
    return {
        "cols": cols, "pages": pages, "font_pt": font_pt,
        "estimated_pages": round(estimated, 4),
        "usage_percent": round(ratio * 100, 2),
        "overflow_percent": round(excess, 2),
        "warnings": warnings,
        **({"unsupported_math": unsupported_math} if unsupported_math else {}),
    }


def main() -> None:
    # Preserve the original positional input, including a file named "studio".
    if sys.argv[1:] in (["studio"], ["studio", "--open"], ["studio", "-h"], ["studio", "--help"]):
        studio = argparse.ArgumentParser(prog=f"{Path(sys.argv[0]).name} studio", description="显示离线工作台地址")
        studio.add_argument("--open", action="store_true", help="用默认浏览器打开工作台")
        args = studio.parse_args(sys.argv[2:])
        path = Path(__file__).resolve().with_name("studio.html")
        if not path.is_file():
            studio.error("缺少同目录下的 studio.html")
        print(path.as_uri())
        if args.open:
            import webbrowser
            if not webbrowser.open(path.as_uri()):
                studio.error("无法启动默认浏览器，请双击 studio.html")
        return

    parser = argparse.ArgumentParser(description="把考场 Markdown 排成可离线打印的 A4 HTML",
                                     epilog="离线工作台：studio [--open]")
    parser.add_argument("input", type=Path)
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--cols", type=int, choices=(2, 3, 4), default=3)
    parser.add_argument("--pages", type=int, choices=(1, 2, 4), default=1, help="目标页数，不截断内容")
    parser.add_argument("--font-pt", type=float, default=6.5)
    parser.add_argument("--theme", choices=THEMES, default="bw-print")
    parser.add_argument("--math", choices=("on", "off"), default="on", help="启用离线 MathML 排版，off 使用旧版格式")
    parser.add_argument("--audit", action="store_true", help="输出容量和可读性报告")
    parser.add_argument("--audit-json", action="store_true", help="向标准输出写入 JSON 审计报告")
    parser.add_argument("--measure", action="store_true", help="用本地无头 Chrome 实测页数、栏占用与横向溢出并写出 metrics.json")
    parser.add_argument("--auto-fit", action="store_true", help="二分搜索 [5.5, 9.0]pt（步长 0.25pt，最多 6 次）选出不超页最大字号")
    parser.add_argument("--metrics-out", type=Path, default=None, help="指定 metrics.json 输出路径（默认跟随 -o 同名 .metrics.json）")
    args = parser.parse_args()
    if not math.isfinite(args.font_pt) or args.font_pt <= 0:
        parser.error("字号必须是有限正数")
    font_pt = args.font_pt
    metrics = None
    metrics_path = None
    try:
        blocks = parse_markdown(args.input.read_text(encoding="utf-8-sig"), args.math)
        unsupported_math = []

        def render(pt):
            # Auto-fit renders the same formulas at several font sizes.
            unsupported_math.clear()
            return render_html(blocks, args.cols, args.pages, pt, args.theme, args.math, unsupported_math)

        if args.auto_fit:
            font_pt, html, metrics = auto_fit_html(render, target_pages=args.pages)
        else:
            html = render(font_pt)
            if args.measure:
                metrics = measure_html(html, target_pages=args.pages, font_pt=font_pt)
        args.output.write_text(html, encoding="utf-8")
        if metrics is not None:
            metrics_path = args.metrics_out or args.output.with_suffix(".metrics.json")
            metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))

    if metrics is not None:
        stream = sys.stderr if args.audit_json else sys.stdout
        print(format_metrics_summary(metrics, metrics_path), file=stream)

    if args.audit or args.audit_json:
        report = audit(blocks, args.cols, args.pages, font_pt, unsupported_math)
        if args.audit:
            stream = sys.stderr if args.audit_json else sys.stdout
            print(f"A4 · {args.cols} 栏 · {font_pt:g}pt · 目标 {args.pages} 页 · "
                  f"估算 {report['estimated_pages']:.2f} 页 · 占用率 {report['usage_percent']:.2f}%", file=stream)
            for warning in report["warnings"]:
                print(f"警告：{warning}", file=stream)
            for item in unsupported_math:
                print(f"  {item['source']}（{item['reason']}）", file=stream)
        if args.audit_json:
            print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
