# A4 速查工作台

考前笔记挤不进一张纸时，把公式、协议和易错点排成多栏 A4，打印前就能看出哪里放不下。

**① 双击使用。** 用新版 Chrome、Edge 或其他支持原生 MathML 的浏览器打开 [studio.html](studio.html)。选模板，在左边粘贴或编辑笔记，点「自动缩放到 1 页」，再点「打印 / 存为 A4 PDF」。单独复制这个文件就能离线用，无需 Python、安装程序或网络。

**② 命令行批量生成。** 使用 Python 3.9+ 标准库。下面的命令需要本机有 Chrome、Edge、Chromium 或 Brave，输出可独立打开的 HTML 及测量报告。

~~~sh
python3 cheatsheet_studio.py examples/math_showcase_demo.md -o formulas.html --math on --auto-fit
~~~

在 macOS 或 Linux 上，可以把课程笔记放在 `notes/` 下，用下面的循环逐份生成。

~~~sh
for note in notes/*.md; do
  python3 cheatsheet_studio.py "$note" -o "${note%.md}.html" --math on --auto-fit || break
done
~~~

## 在浏览器里排一页

- **选模板。** 概率统计与微积分展示公式卡、矩阵和判别条件。计算机网络展示封装、握手和子网计算。法学与管理学展示对比表和案例答题框架。切换模板会保留本次编辑。刷新或关闭前请复制保存 Markdown 原稿。
- **调栏宽。** 长公式宜选 2 栏，综合笔记可用 3 栏，短条目可用 4 栏。字号滑块范围为 6.5–9.5 pt。黑白高对比模式适合激光打印。
- **检查容量。** 自动缩放以 0.1 pt 为步长二分查找最大可用字号。每次用实际 DOM 的 `scrollHeight` 与 A4 版心高度比较，同时检查横向溢出。最小字号仍超页时，预览显示红框和「已超 1 页，请精简内容」，打印按钮暂停使用。可先删去重复定义，拆分大卡片。公式超宽时优先减少栏数。修改内容或切换黑白模式后可重新自动缩放。
- **导出 PDF。** 在打印窗口选择 A4 纵向、100% 缩放，关闭页眉页脚，保留页面定义的边距。页面为 210 × 297 mm，四边各留 7 mm，版心 196 × 283 mm，栏距 3 mm。编辑区、工具条和容量提示均不打印。字体和驱动可能影响分页，保存前核对打印预览的页数和公式边缘。

也可以运行 `python3 cheatsheet_studio.py studio` 获取本地工作台地址，加 `--open` 用默认浏览器打开。

## 笔记写法

支持 `#` 到 `###` 标题、单层有序和无序列表、管道表格、粗体、斜体、行内代码、反引号或波浪线围栏代码。普通表格单元格里的竖线写作 `\|`，代码和公式中的竖线可直接保留。输入的 HTML 作文本显示。

卡片和微图都用单独一行 `:::` 结束。`route` 放题型与解题入口，`formula` 把公式和前提放在一起，`trap` 标注易错点。

~~~markdown
# 概率速查
:::route 圈出题目中的已知事件
| 问法 | 方法 |
| --- | --- |
| 已知 B，求 A | 条件概率 $P(A|B)$ |
| 由结果反推原因 | 贝叶斯公式 |
:::

:::formula 条件概率
前提为 $P(B)>0$。
$$P(A|B)=\frac{P(A\cap B)}{P(B)}$$
:::

:::trap 别交换分母
- $P(A|B)$ 与 $P(B|A)$ 通常不同。
:::
~~~

### 原生 MathML

行内公式用 `$x_i^2$`，块级公式用 `$$...$$`，块级定界符也可独占一行。两种入口均支持分数、上下标、根式、求和、积分和希腊字母等常见 TeX 写法。浏览器直接排版 MathML，全程无需外部脚本。遇到不支持的命令会保留整条原文，便于定位和修改。

~~~markdown
标准误为 $\sigma/\sqrt{n}$。
$$\bar{x}=\frac{1}{n}\sum_{i=1}^{n} x_i$$
$$
\int_0^1 x^2\,dx=\frac{1}{3}
$$
~~~

工作台还支持 `matrix`、`pmatrix`、`bmatrix` 等矩阵环境。用 `&` 分列，`\\` 换行，保持每行列数一致。

~~~markdown
$$A=\begin{bmatrix}a&b\\c&d\end{bmatrix}$$
~~~

命令行另支持 `\(...\)` 和 `\[...\]`。默认 `--math on`，暂未支持矩阵环境。用 `--audit-json` 查看 `unsupported_math` 中的原文和原因。`--math off` 切回旧版 Unicode 与上下标格式。更多示例见[常用公式](examples/math_showcase_demo.md)。

### 三种微图

**分支判别**用 `:::fork`，首行写问题，随后恰好两行 `条件 => 结果`。

~~~markdown
:::fork
是否同一子网？
是 => 解析目的主机的地址
否 => 查找下一跳
:::
~~~

**流程**用 `:::flow`，通过 `->` 连接 2 至 4 个步骤。

~~~markdown
:::flow
应用报文 -> TCP 段 -> IP 包 -> 链路帧
:::
~~~

**双向时序**用 `:::seq`，也兼容 `:::exchange`。首行写 `左方 <-> 右方`。至少一条消息，`->` 发往右方，`<-` 发往左方。

~~~markdown
:::seq
客户端 <-> 服务端
-> SYN
<- SYN + ACK
-> ACK
:::
~~~

## 命令行生成、测量与审计

只生成 HTML 和估算报告时，无需安装浏览器。输入使用 UTF-8，`-o` 指定输出文件，会覆盖同名文件。

~~~sh
python3 cheatsheet_studio.py examples/ml_exam_demo.md -o demo.html --audit
python3 cheatsheet_studio.py examples/networks_2page_stress.md -o networks.html --cols 3 --pages 2 --font-pt 7 --measure
~~~

| 参数 | 默认值 | 作用 |
| --- | --- | --- |
| `--cols` | `3` | 2、3、4 栏 |
| `--pages` | `1` | 1、2、4 页目标，超页仍保留内容 |
| `--font-pt` | `6.5` | 指定正数字号，低于 5.2 pt 时审计提示可读性风险 |
| `--theme` | `bw-print` | 另有 `ink-blue` 和 `high-contrast` |
| `--audit` / `--audit-json` | 关闭 | 按字宽、卡片、表格等估算容量，输出文字或 JSON |
| `--measure` | 关闭 | 按指定字号实测 PDF 页数、各栏占用和横向溢出 |
| `--auto-fit` | 关闭 | 自动测量，在 5.5–9.0 pt 之间以 0.25 pt 步长二分查找，最多 6 轮 |
| `--metrics-out` | 与 HTML 同名的 `.metrics.json` | 指定实测报告路径 |

### 浏览器自动探测

`--measure` 与 `--auto-fit` 使用本地 Chromium 系浏览器的无头模式。探测依次考虑独立测量命令的 `--chrome`、环境变量 `CHROME_BIN`、macOS 应用目录、Linux 和 Windows 常见安装位置、系统 `PATH`。找不到时请安装上述浏览器之一，或把 `CHROME_BIN` 设为本机浏览器可执行文件路径。

~~~sh
python3 measure_layout.py demo.html --out demo.metrics.json
python3 html_audit.py demo.html --json
~~~

实测会临时生成 PDF 来统计页数，再读取 DOM 检查栏宽。报告中的 `actual_pdf_pages` 是 PDF 页数，`column_fill_pct` 是各栏占用率，`horizontal_overflow_elements` 列出超宽元素。若最小候选字号仍放不下，`auto_fit.fitted` 为 `false`，请精简后重试。要保留 PDF，打开输出的 HTML 打印保存。已有 PDF 可用 `python3 html_audit.py demo.html --pdf demo.pdf` 核对页数。

`--audit-json` 的 `estimated_pages` 和 `usage_percent` 是估算值。公式卡应写明前提或适用条件，审计只检查提示词。修改生成页顶部的栏数、字号、主题等只影响当前页面，复用参数请重新生成。

## 测试

~~~sh
python3 -m unittest discover -s tests -v
~~~

默认 macOS Chrome 可执行文件存在时，集成用例会实际启动浏览器测量示例。
