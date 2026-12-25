# A4 速查工作台（a4-cheatsheet-studio）

**👉 点这里直接在线打开使用（零安装、免费开源）：https://537lab.github.io/a4-cheatsheet-studio/**

> 也可以下载仓库里的单个 [studio.html](studio.html)，用新版 Chrome / Edge 双击即可完全离线使用，无需 Python、无需注册、无需联网。

![A4 速查工作台界面预览](docs/preview-workbench.png)

考前笔记挤不进一张纸时，把公式、协议、法条框架和易错点排成多栏 A4，**打印前就能一眼看出哪里放不下**。

## 为什么选它？

| 对比维度 | **a4-cheatsheet-studio** | Word / WPS | LaTeX |
| --- | --- | --- | --- |
| 上手门槛 | 打开网页即用，会粘贴文字就行 | 熟悉，但多栏易跑版 | 需安装环境、学宏包语法 |
| 数学公式 | 原生 MathML 离线直排，支持矩阵 | 公式编辑器逐个点选 | 最强，但配置与报错门槛高 |
| 一页自动缩放 | 一键二分查找最大可用字号 + 超页红框提醒 | 手动调字号/行距反复试 | 需手工调 `geometry` 与字号 |
| 考前结构化 | 内置题型卡 / 公式卡 / 易错卡与三种微图 | 需手动拉文本框和箭头 | 需用 TikZ / tcolorbox |
| 隐私与备份 | 纯本地运行，浏览器自动存草稿 + 一键导出 `.md` | 本地文件 | 本地文件 |
| 适用场景 | 考前 1 页 A4 速查纸 / 复习摘要 / 课程小抄 | 常规作业与报告 | 学术论文与书籍出版 |

## 3 分钟排好一张 A4 速查纸

- **选模板。** 内置「概率统计与微积分」「计算机网络」「法学与管理学」三套示例模板，切换时保留本次编辑。
- **贴笔记 & 自动保存。** 编辑区支持 Markdown 与常用 LaTeX 公式。内容、栏数、字号和黑白模式会自动保存在本机浏览器（`localStorage`），刷新不丢失；建议定期点击右上角 **「导出 .md」** 下载本地备份，之后可用 **「导入 .md」** 读回，也可以直接把 `.md` / `.txt` 文件拖进编辑区。
- **选单面或双面。** 默认排 1 页。切到「2 页（双面）」后，内容先排满正面再排背面；想自己决定从哪里翻面，就单独写一行 `===`（或 `<!-- pagebreak -->`），只认第一个。普通的 `---` 不会翻页。
- **调栏宽。** 长公式宜选 2 栏，综合笔记可用 3 栏，短条目可用 4 栏。字号滑块范围为 6.5–9.5 pt，勾选「黑白高对比」更适合激光打印。
- **检查容量。** 点「自动缩放到 1 页」（双面时为「自动缩放到 2 页」，正反两面分别检测），工具会以 0.1 pt 为步长二分查找最大可用字号，并同时检测纵向超页和表格/代码/公式横向溢出。最小字号仍超页时，预览框会亮红框并暂停打印按钮，提示你先精简内容或减少栏数。
- **导出 PDF。** 点「打印 / 存为 A4 PDF」，在打印窗口选择 **A4 纵向、100% 缩放、关闭页眉页脚**。页面为 210 × 297 mm，四边留白默认 7 mm，版心 196 × 283 mm，栏距 3 mm；内容稍多时可先把页边距改为「紧凑 5mm」，再考虑缩小字号。双面模式输出 2 张 A4 页面，双面打印时选「长边翻转」。编辑区和工具条不会打印出来。

## 常用笔记写法

支持 `#` 到 `###` 标题、单层有序/无序列表、表格、粗体、斜体、行内代码与围栏代码块（```` ``` ```` 或 `~~~`）。价格如 `$5 到 $10` 与带空格乘号 `2 * 3 * 4` 会保持原样，不会被误判成公式或斜体；输入 HTML 会安全转义为纯文本。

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

行内公式用 `$x_i^2$` 或 `\(x_i^2\)`，块级公式用 `$$...$$` 或 `\[...\]`（起止符号可独占一行），可直接粘贴 ChatGPT、DeepSeek、Kimi 的默认公式格式。常见分数、上下标、根式、求和、积分、希腊字母及 `matrix` / `pmatrix` / `bmatrix` 矩阵均由浏览器原生排版，全程零外部脚本。另支持 AI 常用的 `\dfrac` / `\tfrac`、`\binom`、`cases` 分段函数、`aligned` / `align*` 多行推导、`\operatorname*{argmax}`、`\underset` / `\overset` 和集合花括号 `\{1,2\}`。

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
