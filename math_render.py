"""Offline, all-or-nothing translation of a small TeX grammar to MathML."""
from html import escape
import re
import unicodedata

NAMESPACE = "http://www.w3.org/1998/Math/MathML"
DELIMITERS = {"$$": "$$", r"\[": r"\]", r"\(": r"\)", "$": "$"}
GREEK = dict(zip(
    "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma tau upsilon phi chi psi omega".split(),
    "αβγδεζηθικλμνξοπρστυφχψω",
))
GREEK.update({name.title(): char.upper() for name, char in GREEK.items()})
GREEK.update(varepsilon="ϵ", vartheta="ϑ", varphi="ϕ", varpi="ϖ", varrho="ϱ", varsigma="ς")
OPERATORS = "sin cos tan log ln exp min max arg lim det Pr gcd mod".split()
LARGE = {"sum": "∑", "prod": "∏", "int": "∫"}
SYMBOLS = {
    "le": "≤", "leq": "≤", "ge": "≥", "geq": "≥", "neq": "≠", "approx": "≈",
    "equiv": "≡", "propto": "∝", "pm": "±", "mp": "∓", "times": "×", "cdot": "⋅",
    "div": "÷", "to": "→", "rightarrow": "→", "leftarrow": "←", "implies": "⇒",
    "iff": "⇔", "in": "∈", "notin": "∉", "subset": "⊂", "subseteq": "⊆",
    "cup": "∪", "cap": "∩", "forall": "∀", "exists": "∃", "infty": "∞",
    "partial": "∂", "nabla": "∇", "parallel": "∥", "perp": "⊥",
    "dots": "…", "ldots": "…", "cdots": "⋯", "|": "‖", "vert": "|", "Vert": "‖",
    "lfloor": "⌊", "rfloor": "⌋", "lceil": "⌈", "rceil": "⌉",
    "langle": "⟨", "rangle": "⟩", "{": "{", "}": "}",
}
PAIRS = {"(": ")", "[": "]", r"\{": r"\}", r"\lfloor": r"\rfloor",
         r"\lceil": r"\rceil", r"\langle": r"\rangle"}
ACCENTS = {"hat": "^", "bar": "¯", "tilde": "~", "vec": "→"}
SPACES = {",": ".167em", ":": ".222em", ";": ".278em", "!": "-.167em",
          " ": ".333em", "quad": "1em", "qquad": "2em"}
ENVIRONMENTS = ("cases", "aligned", "align*")
# Row spacing such as \\[4pt] has no use here and must not show up as text.
ROW_SPACING = re.compile(r"\\\\\[-?[\d.]+\s*(?:pt|em|ex|mm|cm)\]")
TOKEN = re.compile(r"\\(?:[a-zA-Z]+|.)|\d+(?:\.\d+)?|\s+|.", re.S)


class UnsupportedMath(ValueError):
    pass


class _Parser:
    def __init__(self, source):
        self.tokens = TOKEN.findall(ROW_SPACING.sub(lambda _: "\\\\", source))
        self.pos = 0
        self.font = None

    def peek(self):
        while self.pos < len(self.tokens) and self.tokens[self.pos].isspace():
            self.pos += 1
        return self.tokens[self.pos] if self.pos < len(self.tokens) else ""

    def take(self):
        token = self.peek()
        if not token:
            raise UnsupportedMath("缺少参数或右括号")
        self.pos += 1
        return token

    def group(self):
        if self.take() != "{":
            raise UnsupportedMath("参数需要 {...}")
        return self.row("}")

    def row(self, end=""):
        content = self.until((end,))
        if end:
            self.take()
        return content

    def until(self, stops, allow_empty=False):
        parts = []
        while self.peek() not in stops:
            token = self.take()
            large = token in (r"\sum", r"\prod", r"\int", r"\lim") or (
                token == r"\operatorname" and self.peek() == "*")
            base = self.atom(token)
            scripts = {}
            while self.peek() in ("_", "^"):
                mark = self.take()
                if mark in scripts:
                    raise UnsupportedMath("重复的上标或下标")
                arg = self.take()
                # An unbraced script consumes one TeX token, even in x^23.
                if len(arg) > 1 and arg[0].isdigit():
                    self.pos -= 1
                    self.tokens[self.pos] = arg[1:]
                    arg = arg[0]
                scripts[mark] = self.atom(arg)
            if scripts:
                tag = "m"
                if "_" in scripts:
                    tag += "under" if large else "sub"
                if "^" in scripts:
                    tag += "over" if large else "sup"
                base = f'<{tag}>{base}{scripts.get("_", "")}{scripts.get("^", "")}</{tag}>'
            parts.append(base)
        if not parts and not allow_empty:
            raise UnsupportedMath("空公式或空参数")
        return parts[0] if len(parts) == 1 else "<mrow>" + "".join(parts) + "</mrow>"

    def environment_name(self):
        if self.take() != "{":
            raise UnsupportedMath("环境名需要 {...}")
        name = ""
        while (token := self.take()) != "}":
            name += token
        return name

    def environment(self):
        name = self.environment_name()
        if name not in ENVIRONMENTS:
            raise UnsupportedMath("不支持的环境 " + name)
        aligned = name != "cases"
        rows, cells = "", ""
        column = 0
        while True:
            style = "text-align:left"
            if aligned:
                # Columns alternate right and left. Later pairs start after a gap.
                gap = "0 0 0 1em" if column and column % 2 == 0 else "0"
                style = f"text-align:{'left' if column % 2 else 'right'};padding:{gap}"
            cell = self.until(("&", "\\\\", r"\end"), allow_empty=aligned)
            cells += f'<mtd style="{style}">{cell}</mtd>'
            column += 1
            separator = self.take()
            if separator == "&":
                continue
            rows += f"<mtr>{cells}</mtr>"
            cells, column = "", 0
            if separator == r"\end":
                break
            if self.peek() == r"\end":
                self.take()
                break
        if self.environment_name() != name:
            raise UnsupportedMath("环境首尾不匹配 " + name)
        if aligned:
            return f'<mtable displaystyle="true">{rows}</mtable>'
        return f'<mrow><mo stretchy="true">{{</mo><mtable>{rows}</mtable></mrow>'

    def brace_closes(self):
        r"""Whether the \{ just taken has its \} before the current group or cell ends."""
        depth, opened = 0, 1
        tokens = iter([t for t in self.tokens[self.pos:] if not t.isspace()])
        for token in tokens:
            if token in ("{", r"\begin", r"\left"):
                depth += 1
            elif token in ("}", r"\end", r"\right"):
                if not depth:
                    return False
                depth -= 1
            elif not depth:
                if token in ("&", "\\\\"):
                    return False
                if token == r"\{":
                    opened += 1
                elif token == r"\}":
                    opened -= 1
                    if not opened:
                        return True
            if token in (r"\left", r"\right"):
                next(tokens, None)  # Skip the delimiter, which may itself be a brace.
        return False

    def fence(self, token):
        sized = token == r"\left"
        left = self.take() if sized else token
        symmetric = ("|", r"\|", r"\vert", r"\Vert", ".")
        if left not in PAIRS and left not in symmetric:
            raise UnsupportedMath("无效左括号 " + left)
        expected = PAIRS.get(left, left)
        inner = self.row(r"\right" if sized else expected)
        right = self.take() if sized else expected
        if right not in PAIRS.values() and right not in symmetric:
            raise UnsupportedMath("无效右括号 " + right)
        if right != expected and "." not in (left, right):
            raise UnsupportedMath("左右括号不匹配")

        def fence_op(raw):
            char = SYMBOLS[raw[1:]] if raw.startswith("\\") else raw
            return "" if char == "." else f'<mo stretchy="true">{char}</mo>'

        return f"<mrow>{fence_op(left)}{inner}{fence_op(right)}</mrow>"

    def text(self):
        if self.take() != "{":
            raise UnsupportedMath("文本参数需要 {...}")
        parts = []
        while self.pos < len(self.tokens):
            token = self.tokens[self.pos]
            self.pos += 1
            if token == "}":
                return escape("".join(parts))
            if token in ("{", "$") or token.startswith("\\"):
                if len(token) != 2 or token[1] not in "%&#{}$_,":
                    raise UnsupportedMath("不支持的文本语法 " + token)
                token = " " if token == r"\," else token[1]
            parts.append(token)
        raise UnsupportedMath("文本参数缺少 }")

    def identifier(self, char):
        if not self.font:
            return f"<mi>{char}</mi>"
        # Chromium supports mathvariant=normal. Other alphabets use Unicode.
        if self.font != "mathrm":
            style = "BOLD" if self.font == "mathbf" else "DOUBLE-STRUCK"
            name = unicodedata.name(char, "").removeprefix("LATIN ").removeprefix("GREEK ").replace("LETTER ", "")
            prefix = "" if self.font == "mathbb" and char in "CHNPQRZ" else "MATHEMATICAL "
            try:
                char = unicodedata.lookup(f"{prefix}{style} {name}")
            except KeyError:
                raise UnsupportedMath(f"不支持 {self.font} 字符 {char}") from None
        return f'<mi mathvariant="normal">{char}</mi>'

    def atom(self, token):
        if token == "{":
            return self.row("}")
        if token == r"\}" or (token == r"\{" and not self.brace_closes()):
            return f'<mo stretchy="false">{token[1]}</mo>'
        if token in PAIRS or token == r"\left":
            return self.fence(token)
        if token in PAIRS.values():
            raise UnsupportedMath("未配对的括号 " + token)
        if token[0].isdigit():
            return f"<mn>{token}</mn>"
        if token.isalpha() or unicodedata.category(token[0]).startswith("M"):
            return self.identifier(token)
        if not token.startswith("\\"):
            if token in "}_^$#%&~" or not token.isprintable():
                raise UnsupportedMath("意外的符号或括号 " + token)
            return "<mo>" + escape("−" if token == "-" else token) + "</mo>"
        cmd = token[1:]
        if cmd in ("frac", "dfrac", "tfrac"):
            return f"<mfrac>{self.group()}{self.group()}</mfrac>"
        if cmd == "binom":
            return (f'<mrow><mo>(</mo><mfrac linethickness="0">{self.group()}{self.group()}</mfrac>'
                    "<mo>)</mo></mrow>")
        if cmd in ("underset", "overset"):
            tag = "munder" if cmd == "underset" else "mover"
            script = self.group()
            return f"<{tag}>{self.group()}{script}</{tag}>"
        if cmd == "begin":
            return self.environment()
        if cmd == "operatorname":
            if self.peek() == "*":
                self.take()
            return f'<mi class="op" mathvariant="normal">{self.text()}</mi>'
        if cmd == "sqrt":
            if self.peek() == "[":
                self.take()
                index = self.row("]")
                return f"<mroot>{self.group()}{index}</mroot>"
            return f"<msqrt>{self.group()}</msqrt>"
        if cmd == "text":
            return f"<mtext>{self.text()}</mtext>"
        if cmd in ("mathrm", "mathbf", "mathbb"):
            previous = self.font
            self.font = cmd
            content = self.group()
            self.font = previous
            return content
        if cmd in ACCENTS:
            stretchy = "false" if cmd == "bar" else "true"
            return f'<mover accent="true">{self.atom(self.take())}<mo stretchy="{stretchy}">{ACCENTS[cmd]}</mo></mover>'
        if cmd in GREEK:
            return self.identifier(GREEK[cmd])
        if cmd in OPERATORS:
            return f'<mo movablelimits="false">{cmd}</mo>' if cmd == "lim" else f'<mi class="op">{cmd}</mi>'
        if cmd in LARGE:
            return f'<mo largeop="true" movablelimits="false">{LARGE[cmd]}</mo>'
        if cmd in SPACES:
            return f'<mspace width="{SPACES[cmd]}"/>'
        if cmd in SYMBOLS:
            return f"<mo>{SYMBOLS[cmd]}</mo>"
        if cmd in ("%", "&", "#", "$", "_"):
            return f"<mo>{escape(cmd)}</mo>"
        raise UnsupportedMath("不支持的命令 " + token)


def render_math(token, unsupported_math=None):
    """Render one delimited formula, or preserve its entire escaped source."""
    source = token.strip()
    opening = next(d for d in DELIMITERS if source.startswith(d))
    display = "block" if opening in ("$$", r"\[") else "inline"
    try:
        body = _Parser(source[len(opening):-len(DELIMITERS[opening])]).row()
    except (UnsupportedMath, RecursionError) as exc:
        reason = "公式嵌套过深" if isinstance(exc, RecursionError) else str(exc)
        if unsupported_math is not None:
            unsupported_math.append({"source": token, "reason": reason})
        return escape(token)
    return f'<math xmlns="{NAMESPACE}" display="{display}">{body}</math>'

# Consume code and escaped delimiters first. A closing dollar cannot start a price.
VERBATIM = (
    r"(?P<ticks>\x60+)(?!\x60)[^\n]+?(?<!\x60)(?P=ticks)(?!\x60)"
    r"|\\[$\\]"
    r"|\$\$(?:\\[^\n]|[^\\$\x60\n]|\$(?!\$))*\$\$"
    r"|\\\((?:\\(?!\))[^\n]|[^\\\x60\n])*\\\)"
    r"|\\\[(?:\\(?!\])[^\n]|[^\\\x60\n])*\\\]"
    r"|\$[ \t]+(?![\s$])(?:\\[^\n]|[^\\$\x60\n])+[ \t]+\$(?=$|[\s.,;!?，。；！？、])"
    r"|\$(?![\s$])(?!\d[\d,.]*\s*[，。；、：！？\u3400-\u9fff])(?:\\[^\n]|[^\\$\x60\n])+(?<!\s)\$(?!\d)"
)
INLINE_TOKEN = re.compile(VERBATIM)
