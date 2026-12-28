# A4 速查工作台（a4-cheatsheet-studio）

**👉 点这里直接在线打开使用（零安装、免费开源）：https://537lab.github.io/a4-cheatsheet-studio/**

> 也可以下载仓库里的单个 [studio.html](studio.html)，用新版 Chrome / Edge 双击即可完全离线使用，无需 Python、无需注册、无需联网。

![A4 速查工作台界面预览](docs/preview-workbench.png)

考前笔记挤不进一张纸时，**把 DeepSeek / ChatGPT / Kimi / 豆包整理的复习笔记直接粘贴进来**，自动清理多余格式并排成多栏 A4，**打印前就能一眼看出哪里放不下、哪条公式没认出来**。

## 3 步把 AI 笔记排成允许携带的 A4 考场速查纸

1. **复制指令给 AI**：打开工作台，点击左上角 **「复制给 AI 的整理指令」**，发给 DeepSeek / ChatGPT / Kimi / 豆包并附上你的复习资料，让它按 1 页（约 2500 字）或 2 页（约 5000 字）输出干净 Markdown。
2. **粘贴并自动排好**：回到工作台点 **「粘贴并自动排好」**（或直接在编辑区按 `Ctrl+V` / `⌘V`），自动去掉 `<think>`、寒暄、外层 ` ```markdown ` 围栏，自动拆开行内 `$$...$$`、修正 `$ x^2 $` 空格和中文列表 `1、` / `•`，并自动二分缩放到合适字号（可随时 `Ctrl+Z` / `⌘Z` 撤销）。
3. **超页就点急救条，再导出 PDF**：如果放不下，预览上方会亮出急救条——显示**真正最占面积的 3 个小节**（点击即可定位删除），可一键 **「改用双面 2 页」** 或 **「复制 AI 瘦身指令」**；有公式没认出来也会标橙并支持一键复制修复指令。一切就绪后点 **「打印 / 存为 A4 PDF」**，选 A4、100% 缩放（实际大小）、关闭页眉页脚。

## 为什么选它？

| 对比维度 | **a4-cheatsheet-studio** | Word / WPS | LaTeX |
| --- | --- | --- | --- |
| 上手门槛 | 打开网页即用，粘贴 AI 回复就能排 | 熟悉，但多栏易跑版 | 需安装环境、学宏包语法 |
| 数学公式 | 原生 MathML 离线直排，支持矩阵/分段/对齐 | 公式编辑器逐个点选 | 最强，但配置与报错门槛高 |
| 一页自动缩放 | 一键二分查找最大可用字号 + 宽公式自动微缩 + 急救条 | 手动调字号/行距反复试 | 需手工调 `geometry` 与字号 |
| 考前结构化 | `易错：` / `>` 自动成框，另有题型/公式/易错卡与三种微图 | 需手动拉文本框和箭头 | 需用 TikZ / tcolorbox |
| 隐私与备份 | 纯本地运行，浏览器自动存草稿 + 一键导出 `.md` | 本地文件 | 本地文件 |
| 适用场景 | 考前复习摘要 / 允许携带的 A4 考场速查纸 | 常规作业与报告 | 学术论文与书籍出版 |

## 实用操作与排版细节

- **看示例。** 内置「概率统计与微积分」「计算机网络」「法学与管理学」三套示例，切换时保留本次编辑。
- **竖版 / 横版。** 点「横版」后预览和打印纸张会一起换成 A4 横向；如果浏览器的打印窗口没有跟着切换，请手动选「横向」。
- **四套主题。** 默认「彩色分章」按 `##` 顺序循环五种颜色，方便快速找到章节；另有「经典学院蓝」、省墨的「黑白极锐」，以及带 5 mm 横线和分栏框的「手写底稿」，适合只允许手写 A4 时照着分栏比例抄写。
- **荧光重点。** 用 `==重点==` 标出关键结论：彩色和学院蓝主题显示黄色荧光笔，黑白主题显示下划线，手写底稿显示虚线。`a==b` 这类比较式不会被误认。
- **贴笔记 & 自动保存。** 内容、纸张方向、栏数、字号、行距、页边距和主题会自动保存在本机浏览器（`localStorage`），刷新不丢失；建议定期点击右上角 **「导出 .md」** 下载本地备份，之后可用 **「导入 .md」** 读回，也可以直接把 `.md` / `.txt` 文件拖进编辑区。
- **单面 / 双面与页边距。** 默认排 1 页、7 mm 页边距（另有「紧凑 5mm」和老打印机友好的「宽松 9mm」）。切到「2 页（双面）」后，内容先排满正面再排背面；想自己决定从哪里翻面，就单独写一行 `===`（或 `<!-- pagebreak -->`），只认第一个。普通的 `---` 会画成细分隔线，不会翻页。
- **调栏宽与打印。** 长公式宜选 2 栏，综合笔记可用 3 栏，短条目可用 4 栏，5 栏建议配横版。字号滑块范围为 6.5–9.5 pt；放不下时可先把行距从「标准」（1.36）换成「紧凑」（1.20），不必马上缩小字号；字号小于 7.2 pt 时会温和提醒先试印 1 张确认清晰度。双面打印时选「长边翻转」。编辑区、工具条和急救条都不会打印出来。
- **点击预览定位源码。** 在右侧 A4 预览上点击任意 `##` 标题，会自动高亮并滚动到左侧编辑区对应小节。

## 常用笔记写法

支持 `#` 到 `######` 标题（`####`–`######` 自动归为 `<h3>`；`## 1. ...` / `## 一、...` / `## 第一章 ...` 自动避免双重编号）、单层有序/无序列表、`> ` 引用块（以 `易错` / `注意` / `坑` 开头自动变警示框）、`易错：...` 自动易错卡、`---` 细分隔线、表格（单元格支持 `<br>` 换行）、粗体、斜体、行内代码与围栏代码块（```` ``` ```` 或 `~~~`）。价格如 `$5 到 $10` 与带空格乘号 `2 * 3 * 4` 会保持原样；输入 HTML 会安全转义为纯文本。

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

### 原生 MathML 公式

行内公式用 `$x_i^2$` 或 `\(x_i^2\)`，块级公式用 `$$...$$` 或 `\[...\]`（起止符号可独占一行），可直接粘贴 ChatGPT、DeepSeek、Kimi、豆包的默认公式格式。常见分数、上下标、根式、求和/二重/三重/环路积分、极限与 `argmin`/`argmax`/`sup`/`inf`/`liminf`/`limsup`、希腊字母、`matrix` / `pmatrix` / `bmatrix` / `array`、`cases` 分段函数、`aligned` / `align*` / `align` 多行推导，以及 `\frac12` / `\sqrt2` 简写、`\leqslant`/`\geqslant`、`\bm`/`\boldsymbol`/`\textbf`、`\displaystyle`/`\limits`、`\big`/`\Big`/`\bigl`/`\bigr`、`\boxed`、`\underbrace`/`\overbrace`、`\xrightarrow`、`\pmod`、`\emptyset`、`\therefore`/`\because`、`^\circ` 等均由浏览器原生排版，全程零外部脚本。

~~~markdown
标准误为 $\sigma/\sqrt{n}$。
$$\bar{x}=\frac{1}{n}\sum_{i=1}^{n} x_i$$
$$A=\begin{bmatrix}a&b\\c&d\end{bmatrix}$$
~~~

### 三种微图

- **分支判别 `:::fork`**：首行写问题，随后恰好两行 `条件 => 结果`。
- **流程 `:::flow`**：用 `->` 连接 2 至 4 个步骤。
- **双向时序 `:::seq`**（兼容 `:::exchange`）：首行写 `左方 <-> 右方`，随后用 `->` / `<-` 写消息。

~~~markdown
:::fork
是否同一子网？
是 => 解析目的主机的地址
否 => 查找下一跳
:::

:::flow
应用报文 -> TCP 段 -> IP 包 -> 链路帧
:::

:::seq
客户端 <-> 服务端
-> SYN
<- SYN + ACK
-> ACK
:::
~~~

<details>
<summary><b>开发者 / 命令行批量生成（Python 3.9+，非必须）</b></summary>

命令行仅依赖 Python 3.9+ 标准库；如需实测 PDF 页数与 DOM 溢出（`--measure` / `--auto-fit`），本机需安装 Chrome、Edge、Chromium 或 Brave。

~~~sh
# 单文件生成并自动缩放
python3 cheatsheet_studio.py examples/math_showcase_demo.md -o formulas.html --math on --auto-fit

# 批量生成 notes/ 下的所有笔记
for note in notes/*.md; do
  python3 cheatsheet_studio.py "$note" -o "${note%.md}.html" --math on --auto-fit || break
done

# 打印本地 studio.html 地址（加 --open 用默认浏览器打开）
python3 cheatsheet_studio.py studio --open

# 容量估算与实测示例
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
| `--auto-fit` | 关闭 | 在 5.5–9.0 pt 之间以 0.25 pt 步长二分查找，最多 6 轮 |
| `--metrics-out` | 与 HTML 同名的 `.metrics.json` | 指定实测报告路径 |

命令行另支持 `\(...\)` 和 `\[...\]` 定界符，以及 `cases`、`aligned`、`align*` 环境（暂未支持矩阵环境）。可用 `--audit-json` 查看 `unsupported_math`，或用 `--math off` 切回旧版 Unicode 与上下标格式。更多示例见 [常用公式](examples/math_showcase_demo.md)。

~~~sh
# 运行测试
python3 -m unittest discover -s tests -v
~~~

默认 macOS Chrome 可执行文件存在时，集成用例会实际启动浏览器测量示例。

</details>

## 开源许可

本项目采用 [MITNC-1.0](LICENSE) 许可证：**个人学习与非排除方免费开源**（详见 `LICENSE` 文件中的具体条款）。
