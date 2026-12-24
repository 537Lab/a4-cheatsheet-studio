import unittest

from cheatsheet_studio import audit, parse_markdown
from html_audit import audit_html
from renderer import render_html


FORK = """:::fork
达到阈值？
是 => 报正
否 => 报负
:::"""
FLOW = """:::flow
输入 -> **训练** -> 评估
:::"""
EXCHANGE = """:::exchange
客户端 <-> 服务端
-> `SYN`
<- ACK $x_1$
:::"""


class DiagramParsingTests(unittest.TestCase):
    def test_nested_and_adjacent(self):
        source = f"前文\n:::trap 提醒\n{FORK}\n:::\n{FLOW}\n{EXCHANGE}\n后文"
        before, card, flow, exchange, after = parse_markdown(source)
        self.assertEqual((before.text, after.text), ("前文", "后文"))
        fork, = card.children
        self.assertEqual((fork.kind, fork.text), ("fork", "达到阈值？"))
        self.assertEqual(fork.rows, [["是", "报正"], ["否", "报负"]])
        self.assertEqual(flow.kind, "flow")
        self.assertEqual(flow.rows, [["输入", "**训练**", "评估"]])
        self.assertEqual(exchange.kind, "exchange")
        self.assertEqual(exchange.rows, [["客户端", "服务端"], ["->", "`SYN`"], ["<-", "ACK $x_1$"]])

    def test_flow_limits_and_code_fence(self):
        for steps in (["a", "b"], ["a", "b", "c", "d"]):
            flow, = parse_markdown(":::flow\n" + " ->\n".join(steps) + "\n:::")
            self.assertEqual(flow.rows, [steps])
        code, = parse_markdown(f"```\n{FORK}\n```")
        self.assertEqual((code.kind, code.text), ("code", FORK))

    def test_invalid_diagrams_report_opening_line(self):
        for body in ("fork\nQ\na => A", "fork\nQ\na => A\nb => B\nc => C",
                     "fork\nQ\na =>\nb => B", "fork\nQ\n=> A\nb => B", "fork\nQ\na -> A\nb => B",
                     "flow\na", "flow\na -> -> b", "flow\na->b->c->d->e",
                     "exchange\nA <-> B", "exchange\nA <->\n-> msg", "exchange\nA -> B\n-> msg",
                     "exchange\nA <-> B\nmsg", "exchange\nA <-> B\n<-"):
            with self.subTest(body=body), self.assertRaisesRegex(ValueError, "第 2 行"):
                parse_markdown(f"前文\n:::{body}\n:::")
        for kind in ("fork", "flow", "exchange"):
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, "第 1 行.*未闭合"):
                parse_markdown(f":::{kind}\na -> b")


class DiagramRenderingTests(unittest.TestCase):
    def test_arrows_inline_and_print(self):
        html = render_html(parse_markdown("\n".join((FORK, FLOW, EXCHANGE))), font_pt=5.2)
        for kind in ("fork", "flow", "exchange"):
            self.assertEqual(html.count(f'class="dg-{kind}"'), 1)
        self.assertIn("<strong>是</strong><b>→</b><span>报正</span>", html)
        self.assertIn("<b>→</b><span><strong>训练</strong></span>", html)
        self.assertIn("<b>●</b><span><code>SYN</code></span><b>→</b>", html)
        self.assertIn('<b>←</b><span>ACK <span class="math">x<sub>1</sub></span></span><b>●</b>', html)
        self.assertEqual(html.count("<b>→</b>"), 5)
        self.assertRegex(html, r"\.dg-fork, \.dg-flow, \.dg-exchange \{[^}]*max\(5.2pt, 1em\)[^}]*break-inside: avoid")
        self.assertRegex(html, r"\.dg-flow \{[^}]*display: flex;[^}]*flex-wrap: wrap")
        self.assertNotRegex(html, r"<svg|<text\b|https?://|@import")

    def test_escape_every_field(self):
        payload = '</span><img src=x onerror="alert(1)"><script>bad()</script>'
        source = """:::fork
BAD
BAD => BAD
BAD => BAD
:::
:::flow
BAD -> **BAD**
:::
:::exchange
BAD <-> BAD
-> `BAD`
<- $BAD$
:::""".replace("BAD", payload)
        html = render_html(parse_markdown(source))
        self.assertEqual(html.count("&lt;img"), 11)
        self.assertNotIn("<img", html)
        self.assertEqual(html.count("<script>"), 1)

    def test_capacity_includes_messages(self):
        short = audit(parse_markdown(EXCHANGE))
        long = audit(parse_markdown(EXCHANGE.replace("<- ACK", "-> 请求\n" * 100 + "<- ACK")))
        self.assertGreater(long["usage_percent"], short["usage_percent"])
        self.assertIn("高于整栏", long["warnings"][0])


class DiagramAuditTests(unittest.TestCase):
    def test_valid_diagrams_with_inline_markup(self):
        html = render_html(parse_markdown("\n".join((FORK, FLOW, EXCHANGE))))
        report = audit_html(html)
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["warnings"], [])

    def test_empty_fields_and_missing_rows(self):
        cases = (
            (FORK, "达到阈值？"), (FORK, "是"), (FORK, "报负"),
            (FORK, "<div><strong>是</strong><b>→</b><span>报正</span></div>"),
            (FLOW, "输入"), (FLOW, "训练"),
            (EXCHANGE, "服务端"), (EXCHANGE, "SYN"),
        )
        for source, field in cases:
            kind = source.splitlines()[0][3:]
            with self.subTest(field=field):
                html = render_html(parse_markdown(source)).replace(field, "  ", 1)
                report = audit_html(html)
                self.assertFalse(report["ok"])
                self.assertIn(f".dg-{kind}", report["failures"][0])

    def test_missing_arrow_even_when_text_contains_an_arrow(self):
        for source, arrow in ((FORK, "→"), (FLOW, "→"), (EXCHANGE, "→"), (EXCHANGE, "←")):
            with self.subTest(source=source, arrow=arrow):
                html = render_html(parse_markdown(source + "\n→ ←"))
                for replacement in ("", "<b></b>"):
                    bad = html.replace(f"<b>{arrow}</b>", replacement, 1)
                    report = audit_html(bad)
                    self.assertFalse(report["ok"])
                    self.assertIn("缺失箭头", report["failures"][0])

    def test_unbreakable_text_warns_without_failing(self):
        token = "data_" * 20
        for source in (token, f"`{token}`", f"```\n{token}\n```", FLOW.replace("输入", token)):
            with self.subTest(source=source):
                report = audit_html(render_html(parse_markdown(source)))
                self.assertTrue(report["ok"], report)
                self.assertIn("超长不可断行", report["warnings"][0])
                self.assertIn("拆行", report["warnings"][0])
        self.assertEqual(audit_html(render_html(parse_markdown("中文" * 100)))["warnings"], [])
        split = "a" * 30 + "**" + "β" * 30 + "**"
        self.assertIn("拆行", audit_html(render_html(parse_markdown(split)))["warnings"][0])
        blocks = parse_markdown("a" * 45)
        self.assertEqual(audit_html(render_html(blocks, cols=2))["warnings"], [])
        self.assertIn("单栏", audit_html(render_html(blocks, cols=4))["warnings"][0])
