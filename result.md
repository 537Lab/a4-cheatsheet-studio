# A4 速查工作台交付记录

## 改动

- `html_audit.py` 延迟求值类型注解，修复 Python 3.9.6 在 `Path | None` 处的导入异常。
- `measure_layout.py` 按显式参数、CHROME_BIN、常见安装路径和 PATH 查找浏览器，缺失时给出中文安装说明。
- `cheatsheet_studio.py` 新增 `studio [--open]` 和 `:::seq`。复用原有时序图渲染，保留名为 studio 的输入文件用法。
- `studio.html` 为独立离线工作台，包含三套模板、Markdown、卡片、微图、原生 MathML、矩阵、实时 A4 预览、字号二分查找、超限提示及黑白打印。矩阵支持限于工作台。
- `README.md` 说明双击使用、命令行批处理、公式、微图、浏览器测量和打印设置。
- `tests/test_py39_and_studio.py` 新增 8 项标准库测试。未改已有测试或 `renderer.py`，未引入依赖。

## 本地验证

发现 52 项，包含原有 44 项和新增 8 项。已确认本机装有 Chrome，原有 `test_measure_layout.ChromeIntegrationTests.test_real_chrome_measure_ml_demo` 会直接启动浏览器。按沙箱禁令，以下命令通过 `-k` 仅排除这一项，未执行无筛选套件。

| 解释器 | 原有通过 | 新增通过 | 合计通过 | 失败 / 错误 | 未运行 | 退出码 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 系统 Python 3.9.6 | 43 | 8 | 51 | 0 / 0 | 1 | 0 |
| 虚拟环境 Python 3.11.16 | 43 | 8 | 51 | 0 / 0 | 1 | 0 |

实际执行的双版本验收命令如下。

~~~sh
export PYTHONDONTWRITEBYTECODE=1
for py in /usr/bin/python3 "$HOME/.hermes/hermes-agent/venv/bin/python"; do
  "$py" -V
  "$py" -m unittest discover -s tests -v -k test_diagrams -k test_mathml -k SolverTests -k test_studio -k test_py39_and_studio
  code=$?
  echo "unittest exit=$code"
  if [ "$code" -ne 0 ]; then exit "$code"; fi
done
~~~

另用以下命令执行新增测试，8 项通过，退出码 0。测试用当前解释器运行 CLI 实际写出含 MathML 和三种微图的 HTML，再调用 HTML 审计。打开浏览器的调用和跨平台安装路径使用模拟对象。

~~~sh
PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m unittest discover -s tests -p test_py39_and_studio.py -v
~~~

使用本机已有 Node 检查内联脚本语法及模板解析，退出码 0。三套模板分别输出 47、5、0 个 MathML 公式，无原文回退。另检查了转义、未知公式回退和多行根式，退出码 0。Node 仅用于本次独立检查，工作台无需安装 Node。

~~~sh
node <<'NODE'
const js = require("fs").readFileSync("studio.html", "utf8").split("<script>")[1].split("</script>")[0];
new Function(js);
const output = new Function(js.split("const source = document")[0] + "return drafts.map(markdown)")();
for (const html of output) {
  if (html.includes('class="raw"')) throw Error("模板出现原文回退");
  console.log((html.match(/<math /g) || []).length);
}
NODE
~~~

以下检查使用模拟尺寸验证字号选择与超限提示，33 个高度边界和 1 个横向溢出场景全部通过，退出码 0。未测量真实 DOM。

~~~sh
node <<'NODE'
const assert = require("node:assert/strict");
const js = require("node:fs").readFileSync("studio.html","utf8").split("<script>")[1].split("</script>")[0];
let threshold, horizontal;
const font={min:"6.5", max:"9.5"}, printButton={};
const sheet={style:{},get scrollHeight(){return parseFloat(this.style.fontSize)*100},getBoundingClientRect(){return {bottom:this.scrollHeight}},get scrollWidth(){return horizontal?801:800},querySelectorAll(){return []}};
const area={clientWidth:800,get clientHeight(){return threshold*100},getBoundingClientRect(){return {bottom:this.clientHeight}}};
const usage={classList:{toggle(key,on){usage.over=on}}},paper={classList:{toggle(key,on){paper.over=on}}};
const document={getElementById(){return {}}};
const fit = new Function("font","sheet","area","usage","paper","printButton","document",js.slice(js.indexOf("function overflow()"),js.indexOf("function render()"))+";autoFit();");
for (let i=64; i<=96; i++) {
  threshold = i/10;
  fit(font,sheet,area,usage,paper,printButton,document);
  assert.equal(font.value, Math.min(9.5,Math.max(6.5,threshold)));
  assert.equal(printButton.disabled, threshold < 6.5);
  assert.equal(paper.over, threshold < 6.5);
  if(threshold<6.5) assert.equal(usage.textContent,"已超 1 页，请精简内容");
}
horizontal=true;
fit(font,sheet,area,usage,paper,printButton,document);
assert.equal(font.value,6.5);
assert.equal(printButton.disabled,true);
console.log("33 vertical thresholds + 1 horizontal overflow passed (synthetic dimensions)");
NODE
~~~

## 待主控集成验证

- 在允许启动浏览器的环境中，用两套解释器运行无筛选的 `-m unittest discover -s tests -v`，核实原有 Chrome 实测用例。
- 双击工作台或用 `studio --open` 打开，检查三套模板、公式、微图、栏数切换、真实 DOM 自动缩放和超页红框。打印彩色及黑白 A4 PDF，确认页数、边距和控件隐藏。
- 实机核验 `--measure` 与 `--auto-fit` 的 PDF 页数、横向溢出和测量报告，以及不同平台的浏览器启动。
