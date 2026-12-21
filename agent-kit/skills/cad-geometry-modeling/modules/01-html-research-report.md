# 模块 01 · 几何调研报告 HTML 风格与工程可视化规范

本模块固化自多仓真实几何内核攻关沉淀的统一 HTML 报告体系（涵盖白盒探针展示、单一工况 2D/3D 解剖、多核全矩阵量化测评、算法完全指南、工业测试基准看板与离线交互操作台）。

需要查阅可直接复用的 CSS 设计令牌、纯 Canvas 2D 同步 3D 视口代码、1:1 矢量 2D 工程 SVG 引擎与原型自检表时，按需读取：

- 原型选型矩阵与交付自检表：[../references/html-report/archetypes-and-checklist.md](../references/html-report/archetypes-and-checklist.md)
- 标准化 CSS 设计令牌与布局样式：[../references/html-report/design-tokens.css](../references/html-report/design-tokens.css)
- 零依赖纯 Canvas 2D 多视口同步 3D 引擎：[../references/html-report/canvas-3d-viewer.js](../references/html-report/canvas-3d-viewer.js)
- 1:1 真实坐标 2D 工程解剖 SVG 引擎：[../references/html-report/svg-2d-anatomy.js](../references/html-report/svg-2d-anatomy.js)

---

## 1. 五大核心设计原则

### 原则 1 · 零外部依赖，离线单文件优先（Zero-CDN Self-Contained）
- **默认零外链**：不引入外网 Google Fonts、Unpkg、jsDelivr、Three.js 或 Tailwind CDN；内网、邮件、微信发送或双击 `file://` 打开必须 100% 完整渲染与交互。
- **两种离线数据打包模式**：
  - **纯单文件内联模式（调研报告 / 工况解剖 / 算法指南 / 操作台）**：所有 CSS、JS、SVG、紧凑 JSON 网格（`const DATA = {...}`）和可选 Base64 图片全部内联在一个 `.html` 文件中。
  - **半静态数据分包模式（40+ 用例大型基准看板）**：使用 `<script src="data/bundle.js">` 与 `<script src="data/meshes_bundle.js">` 挂载全局数据，避开浏览器 `file://` 下 `fetch()` 的 CORS 限制，同时保留 `fetch()` 兜底。
- **单文件体积控制**：若嵌入多工况 3D 网格，构建阶段必须执行三角形抽稀与 2 位小数精度裁剪（典型单视口 400–1200 三角形、100–200 特征折线），保证页面拖拽流畅、总文件体积可控。

### 原则 2 · 结论与证据前置（Evidence-First Narrative）
报告阅读动线严格遵循「**先给反差与定论 → 再给可交互 3D/2D 实证 → 再给全量对照表 → 最后给机理与边界拆解**」：
1. **顶部语境定位**：标清基准模型/几何参数、实测内核版本与数据来源（如 `OCCT 8.0.2` / `SW 2026` / `NX 2606`）。
2. **首屏结论锚定**：
   - 机制/架构调研类：使用 **一句话通俗类比条（`.analogy-strip`，左侧 `4px` 主色竖条）** 降低阅读门槛；
   - 对比/测评类：使用 **Executive KPI 卡片行（2~4 列，顶边 `4px` 引擎主题色 + 核心数字 + 占比进度条 + 语义误差说明）**，或在需要区分崩溃/报错/静默破体时顶部放置 **T0–T5 预检分流漏斗**。
3. **专项解耦澄清卡**：若不同内核存在「算法求解一致但底层拓扑限制导致 B-Rep 通过率不同」等关键差异，必须置顶独立左边框强调卡片说清归因，避免读者误判。

### 原则 3 · 精密工业视觉系统（Industrial Precision）
- **低饱和高对比浅色工程基调（默认）**：
  - 页面底色 `#f6f8fa` 或 `#f1f5f9`，工作面板 `#ffffff`，柔和次表面 `#f8fafc` / `#f0f4f7`，代码/轨迹黑盒终端 `#0f172a`。
  - 主文本 `#0f172a` / `#101828`，正文 `#334155` / `#344054`，次要说明 `#475569` / `#64748b`，细边框 `#d0d7de` / `#e2e8f0`。
  - 面向内网长时阅读的操作台/文档页，可按原型 E 启用 `color-scheme: light dark` + `light-dark()` + 右上角主题切换（跟随系统 / 浅色 / 深色）。
- **严格克制的排版与防套娃规则**：
  - 字体栈：无衬线 `"PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif`；等宽 `"JetBrains Mono", "SF Mono", "Cascadia Code", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace`。
  - 严格控制正文区字号阶梯（标题 / 正文 / 辅助小字 3 档），全部坐标、体积、误差、通过率强制启用 `font-variant-numeric: tabular-nums`。
  - 叙述段落控制阅读行宽 `max-width: 65ch–72ch`；同一面板内避免卡片套卡片超过两层，优先用细分隔线、左侧 `3px` 状态条与留白建立层次。

### 原则 4 · 固定引擎与几何语义色盘（Semantic Color System）
在同一报告乃至同一系列报告中，保持语义色彩一致，绝不随机换色：

| 语义角色 | 主色 Hex | 浅底 Hex | 典型用途 |
| :--- | :--- | :--- | :--- |
| **基准 / 原生基线** | `#334155` / `#475569` | `#f1f5f9` | 原生 OCCT、基准体、默认对照组 |
| **自研主方案 / 探针主题 / R1** | `#007377` / `#0d9488` | `#e6f4f4` / `#f0fdfa` | 探针主色、主算法对齐态、Regime 1 |
| **商业核 NX / 工程蓝 / Info** | `#0284c7` / `#1d4ed8` | `#e0f2fe` / `#eff6ff` | Siemens NX 实测、主交互强调色、筛选激活态 |
| **商业核 SW / 对齐态 / R2** | `#6d28d9` / `#7c3aed` | `#ede9fe` / `#f5f3ff` | SolidWorks 对标、SW 对齐版、Regime 2 |
| **偏差 / 旧方案 / 失败拒算** | `#e11d48` / `#b91c1c` | `#fff1f2` / `#fef2f2` | 误差项、历史旧矩阵、Guardrail 拒算、FAIL |
| **真值标杆 / 距离 `D` / 警告** | `#d97706` / `#ea580c` | `#fffbeb` / `#ffedd5` | 实机真值星标、几何距离标注 `D`、隐藏子特征、WARN |
| **角度 `α` / 零误差通过 / OK** | `#059669` / `#15803d` | `#d1fae5` / `#f0fdf4` | 几何角度扇形 `α`、0.000000 mm 重合、PASS |

### 原则 5 · 现代 Web 可访问性与响应式标准
- **原生模态弹窗**：3D 对比弹窗与大图 Lightbox 优先使用原生 `<dialog closedby="any">`，并附带 Safari 点击弹窗外区域自动关闭的 8 行兜底脚本，配置 `dialog:modal { overscroll-behavior: contain; }`。
- **容器查询响应式矩阵表**：所有宽数据表必须包裹在 `.table-wrapper`（`overflow: auto; container-type: inline-size;`）内，表头 `thead th` 与首列 `tbody th` 使用 `position: sticky`；窄容器（`@container (width < 640px)` 或 `880px`）自动切换卡片堆叠布局并通过 `data-label` 显示字段名。
- **语义化交互与动效克制**：标签页使用 `role="tablist"` / `role="tab"` / `aria-selected` / `hidden="until-found"`；分步器使用 `aria-pressed`；所有可点击控件提供 `:focus-visible` 焦点环；折叠边界说明使用原生 `<details>/<summary>`；尊重 `@media (prefers-reduced-motion: reduce)`。

---

## 2. 五大标准原型与选型指南

动笔前先按任务性质选择 1 种主原型（详见 [archetypes-and-checklist.md](../references/html-report/archetypes-and-checklist.md)）：

| 原型 | 顶栏风格 | 容器宽 | 核心交互组件 | 典型适用任务 |
| :--- | :--- | :--- | :--- | :--- |
| **A · 白盒机制/探针调研页** | 毛玻璃粘性单行顶栏 + Opening + 类比条 | `1180px` | 4 层竖排 Tablist + KV Inspector + 视角切换 Tab + 交互 SVG + 调用轨迹黑盒控制台 + `<details>` 边界手风琴 | 剖析商业/开源内核白盒机制、API 探针能力、特征树与重建顺序 |
| **B · 单一工况 2D/3D 解剖页** | 深海工程渐变 Hero + 上下文胶囊徽章 | `1480px` | 4 列 KPI 卡（含进度条）+ 2×2 同步交互 3D Canvas + 2×2 1:1 矢量 2D 解剖 SVG（带聚焦高亮）+ 多方叠图 checkbox + 全维参数表 + Insight Box | 深度拆解单一高反差工况的多核几何定义分歧 |
| **C · 多核全矩阵测评 / 算法指南** | 深海渐变 Hero + 粘性锚点导航 | `1440px`（测评）/`820px`（精读） | KPI/T0–T5 漏斗 + 归因澄清卡 + 工况切换同步 3 视口 3D + 扫参跃变图 + 粘性明细表 + Base64 图集 Lightbox / 深色公式框 | 大规模参数矩阵对标、相变跃变报告、手机端离线算法精读指南 |
| **D · 工业测试基准看板** | 深墨正式顶栏 `.topbar` + Meta Pills | `1560px` | 引擎通过率三色条 + 分类快筛卡 + 4 维粘性筛选栏 + 5 列容器查询矩阵表 + `<dialog>` 双视口 3D 弹窗 | 多领域回归测试集验收进度、CI 状态与 STEP 下载总台 |
| **E · 离线交互操作台 / 指南** | 粘性双色顶栏 + 主题切换下拉 | `1120px` | `light-dark()` 双主题 + 参数联动工作台 + 一键复制按钮 + 分段控件 + 原地校验器 | 内网部署指引、首日验收一键提问台、调试命令速查台 |

---

## 3. 核心可视化模块工程规范

### 3.1 零依赖纯 Canvas 2D 多视口同步 3D 对比
当报告需要展示多个内核/方案的真实 3D B-Rep 实体模型且必须零 CDN 离线运行时，直接采用 [canvas-3d-viewer.js](../references/html-report/canvas-3d-viewer.js) 规范：
- **标准紧凑网格 JSON 结构**：
  ```json
  {
    "center": [0.0, 12.5, 25.0],
    "radius": 65.0,
    "v": [x0, y0, z0, ...],
    "bt": [i0, i1, i2, ...],
    "ct": [j0, j1, j2, ...],
    "e": [[x0, y0, z0, x1, y1, z1, ...], ...]
  }
  ```
  其中 `v` 为展平顶点坐标（mm，保留 2 位小数），`bt` 为基准体三角索引，`ct` 为高亮特征新面（圆角/倒角/阵列新增面）三角索引，`e` 为特征棱边折线数组。
- **必配交互栏**：
  - 视角预设按钮（如「特写」「等轴测」「正立面」「仰视/俯视」）；
  - `显示特征棱边` 勾选框 + `高亮特征新面` 勾选框；
  - 任意视口按住左键拖拽即同步旋转全部视口，滚轮同步缩放（支持 `touch-action: none` 与高清 `devicePixelRatio`）。

### 3.2 1:1 真实坐标矢量 2D 工程解剖 SVG
当需要精准展示「距离 `D` 量在哪条边、角度 `α` 量在哪个夹角、虚拟球心/等距面如何相交」时，采用 [svg-2d-anatomy.js](../references/html-report/svg-2d-anatomy.js) 规范：
- **严禁手写魔数像素**：所有实体轮廓、辅助圆弧、切线、垂足、尺寸线统一经 `makeWorldMapper(xmin, xmax, zmin, zmax, W, H, pad)` 从真实世界坐标等比映射到 SVG `viewBox`。
- **图层聚焦高亮（Progressive Focus）**：为关键几何元素附加语义类（如 `layer-d`、`layer-a`、`layer-aux`、`dim-non-d`、`dim-non-a`），配合顶部按钮一键将无关元素淡化至 `opacity: 0.16`，让非本领域读者也能 3 秒看懂分歧根源。
- **防重叠胶囊标注**：使用 `pillLabel(x, y, text, bg, border, fg, cls, anchor)` 自动按中英文字符宽度估算外框尺寸并加白底/浅色底与细边框，防止文字与辅助线粘连。

### 3.3 大规模实验报告的 Python 构建流
对于多工况对比报告（>5 组工况或含 3D 网格与多张 PNG 图集），推荐用独立的 Python 构建脚本生成 HTML（而非手改数万行大文件）：
1. 上游实验脚本将指标落盘为结构化 `JSON`/`JSONL`，并将各实体网格导出为紧凑 `{v, bt, ct, e}` JSON；
2. 构建脚本读取 JSON + 可选将 `docs/assets/<slug>/*.png` 转为 `data:image/png;base64,...`，写入目标 HTML；
3. 若从日志/源码元信息抽取字段，构建脚本写入前必须过滤非豁免源码后缀；
4. 生成完成后立即执行门禁脚本校验。

---

## 4. 标准生成与验收流程

1. **选型起稿**：先按场景确定原型（A/B/C/D/E），可用脚手架快速生成干净骨架：
   ```bash
   python3 <skill_dir>/scripts/scaffold_html_report.py \
     --archetype anatomy \
     --title "工况解剖：示例专题" \
     --output docs/example-report.html
   ```
   支持 `--archetype probe | anatomy | benchmark | dashboard | workbench`。
2. **填充真实数据与可视化**：按需引入 `references/html-report/` 中的设计令牌、同步 3D Canvas 与 1:1 2D SVG 代码块，填入真实内核实测数据。
3. **运行交付前强制门禁**（必须全绿通过后才可交付）：
   ```bash
   python3 <skill_dir>/scripts/check_html_report.py docs/example-report.html
   ```
   门禁会自动检查：
   - 源码后缀脱敏（非 OCCT / FreeCAD 豁免的 `\.[ch]pp` 命中数必须为 `0`）；
   - 敏感信息（Tailscale IP、Bearer Token、硬编码本机绝对路径 `/Users/` 或 `C:\Users\`）；
   - 离线纯净度（外部 CDN `http://` / `https://` `<script>` 与 `<link>`）；
   - 结构完整性（`lang="zh-CN"`、`viewport`、`<title>`、`<h1>`、未替换占位符、`tabular-nums` / 响应式表建议、`<dialog>` 兼容性提示）。
4. **视觉与交互抽查**：交付前确认在浅色（及若启用深色模式）下对比度清晰、表格窄屏不撑破页面、3D 视口拖拽同步与 2D 聚焦高亮均无报错。
