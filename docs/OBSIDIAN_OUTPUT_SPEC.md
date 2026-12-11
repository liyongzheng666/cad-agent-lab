# Obsidian 活文档与白板输出规范（Obsidian Output Spec）

本规范定义了如何将 AI 辅助工程研发的产出**无缝、零拷贝、结构化**地沉淀到 Obsidian 中，使其既是一个干净清爽的个人/团队技术知识库，也能直接作为开源项目文档或技术博客底稿。

---

## 1. 核心架构：独立代码库 + 软链聚合极简主库

不要把几百 MB 的代码仓、构建产物和 CAD 临时文件直接塞进 Obsidian Vault（会拖慢索引并污染搜索），也不要手动来回复制 `.md` 文件。

推荐采用 **「项目仓原生 `docs/` + Obsidian 主库 `Projects/` 软链聚合」** 架构：

```text
~/workspace/                          # 各独立 Git 研发仓库
├── my-cad-kernel/
│   ├── src/
│   └── docs/                         # ⭐ 唯一真相源（受项目 Git 版本管理）
│       ├── 2026-01-15-fillet-design.md
│       ├── visual-progress-report.md
│       ├── 2026-01-15-fillet-whiteboard.canvas
│       └── assets/
│           └── fillet-v1/
│               ├── fig1_math_2d.png
│               └── fig2_results_3d.png
└── another-project/
    └── docs/

~/Obsidian/CAD-Lab-Vault/             # 极简 Obsidian 主库（只装 2 个插件）
├── Welcome.md                        # 主库导航入口
├── Daily/                            # 每日笔记（记录跨项目灵感与当日复盘）
├── Templates/                        # 4 套标准模板
└── Projects/
    ├── _索引.md                      # Dataview 自动聚合表格（零人工维护目录）
    ├── my-cad-kernel -> ~/workspace/my-cad-kernel/docs      # 软链！
    └── another-project -> ~/workspace/another-project/docs  # 软链！
```

### 为什么极简主库只装 2 个插件？
- **主题**：推荐 **Baseline**（现代、留白克制、对表格/Callout/深浅色支持极佳）。
- **必需插件 1**：**Dataview** — 仅用于 `Projects/_索引.md` 自动列出全部软链项目的最新文档与修改时间。
- **可选插件 2**：**Style Settings** — 微调主题配色与卡片样式。
- **原则**：所有文档保持**纯标准 Markdown + Obsidian 原生语法**（YAML Frontmatter、Callout、KaTeX、WikiLink、JSON Canvas），即使离开 Obsidian 在 GitHub / VS Code / Antigravity 中阅读也完全不碎裂。

---

## 2. 四类标准输出产物（The 4-Artifact Kit）

每个正式工程里程碑或研究专题，按以下四件套输出到项目 `docs/` 目录：

| 产物类型 | 推荐命名 | 核心作用 | 适用受众 |
| --- | --- | --- | --- |
| **1. 工程设计与数学规格书** | `YYYY-MM-DD-<slug>-design.md` | 写透问题背景、数学推导、数据结构、算法流水线与护栏约束 | 深度复盘、代码审查、新人上手 |
| **2. 跨引擎量化对比报告** | `benchmark-report.md` | 记录正交用例矩阵、假设证伪统计、Local vs SW 逐用例精度表 | 客观验证、论文/博客数据支撑 |
| **3. 里程碑视觉进度看板** | `visual-progress-report.md` | 顶部总进度表格 + 分里程碑 3D/2D 实测拼图 + 一句话结论 | 快速同步进展、项目全景展示 |
| **4. 全景架构白板** | `YYYY-MM-DD-<slug>-whiteboard.canvas` | 2D 空间化呈现「痛点 → 理论 → 架构 → 实测图集 → 结论」的逻辑连线 | 宏观架构思考、汇报演示 |

---

## 3. Markdown 书写铁律（AI 与人类共同遵守）

### 3.1 统一 YAML Frontmatter（便于 Dataview 筛选与归档）

每篇正式文档顶部必须包含精简清晰的 Frontmatter：

```yaml
---
title: 悬崖边扫描圆角 V1 工程设计与数学规格
project: occt-swept-fillet
type: design-spec        # 可选: design-spec | benchmark-report | visual-progress | daily
status: completed        # 可选: draft | in-progress | completed | archived
milestone: V1
created: 2026-01-15
updated: 2026-01-18
tags:
  - cad
  - solidworks-oracle
  - geometry-kernel
---
```

### 3.2 Obsidian Callout 语义分工

统一使用标准 Callout 类型，避免大段纯文字堆砌：

- `> [!NOTE]`：背景上下文、参数约定、单位说明（如“本文线性单位均为 mm”）。
- `> [!TIP]`：最佳实践、快捷入口（如总装文件路径、一键复现命令）。
- `> [!IMPORTANT]`：核心数学定理、不可违背的架构铁律。
- `> [!WARNING]`：边界限制、已知差异、跨平台注意事项。
- `> [!CAUTION]`：高危操作、安全提醒、绝对禁区。

### 3.3 数学公式（KaTeX）约定

- 独立公式块使用 `$$ ... $$` 并前后空行；行内变量与简短公式使用 `$...$`。
- 公式中文本单位使用 `\text{mm}`、`\text{mm}^3`，避免斜体单位污染阅读。
- 关键物理量首次出现时必须标明单位与坐标系方向。

### 3.4 图片与静态资源（`assets/`）约定

1. **目录归属**：每个专题的图片集中放入 `docs/assets/<topic-slug>/`，禁止散落在根目录或引用电脑 `/tmp`、`/Users/...` 绝对路径。
2. **命名规则**：`fig<序号>_<模块>_<类型>.png`，例如：
   - `fig1_v1_math_2d.png`（2D 截面与数学标注）
   - `fig2_v1_solved_3d.png`（3D 实算多图网格对比）
   - `fig3_v1_guardrails.png`（护栏拒算边界示意）
3. **Markdown 引用**：一律使用**相对路径**标准 Markdown 图片语法 `![图注](assets/<topic-slug>/fig1_v1_math_2d.png)`，保证 Obsidian、GitHub、VS Code 三端同时正常渲染！

---

## 4. Obsidian JSON Canvas 白板规范（1.0）

`.canvas` 文件本质是标准 JSON（[JSON Canvas 1.0](https://jsoncanvas.org/)），AI 可以直接用 Python 精确计算坐标并生成**零重叠、视觉整齐**的架构白板。

### 4.1 布局与配色约定

- **顶部横幅（Banner）**：单个宽 `text` 节点置顶（如 `x: 0, y: -220, width: 1800, height: 150, color: "5"`），写明标题、核心指标徽章与里程碑通过率。
- **分区容器（Group）**：按逻辑流从左到右（或上到下）划分 3~5 个 `group`：
  - `color: "1"`（红）：痛点 / 问题定义 / 失效机理
  - `color: "2"`（橙）：约束边界 / 护栏条件
  - `color: "3"`（黄）：跨引擎对比 / 实验矩阵
  - `color: "4"`（绿）：核心算法 / 已验证实现
  - `color: "5"`（青）：全景总结 / 量化成果 / 里程碑横幅
  - `color: "6"`（紫）：未来路线 / 演进方向
- **留白与防重叠铁律**：
  - Group 内子卡片距离 Group 边框至少留 `40px` 内边距（顶部留 `60px` 给 Group 标题栏）；
  - 相邻卡片之间至少留 `40px` 间距；
  - Group 之间至少留 `120px` 通道给 `edges` 连线和标签；
  - 文本卡片高度宁大勿小（防止滚动条截断文字），图片卡片宽高比尽量匹配原图。

### 4.2 Canvas 内嵌图片路径铁律（极易踩坑！）

> [!WARNING]
> **Obsidian Canvas 的 `file` 节点路径是相对于 Vault 根目录的，而不是相对于 `.canvas` 文件本身！**

例如，当你的项目软链挂在 `Vault/Projects/my-project/` 下时：
- ✅ 正确：`"file": "Projects/my-project/assets/v1/fig1_results_3d.png"`
- ❌ 错误：`"file": "assets/v1/fig1_results_3d.png"` 或 `"file": "../assets/..."`（在 Obsidian 中会显示找不到文件！）

本仓库自带的脚手架脚本 `scripts/scaffold-obsidian-report.py` 已通过 `--vault-project-name` 自动按此规范生成合规的 `.canvas` 文件。

---

## 5. 一键挂载与脚手架命令

### 5.1 把任意代码项目 `docs/` 挂载到 Obsidian 主库

```bash
./scripts/link-project-to-vault.sh /path/to/your-project/docs ~/Obsidian/CAD-Lab-Vault your-project
```

挂载后打开 Obsidian 中的 `Projects/_索引.md`，Dataview 表格会自动发现该项目的全部 Markdown 文档并按修改时间倒序展示。

### 5.2 一键生成新专题四件套骨架

```bash
python3 scripts/scaffold-obsidian-report.py \
  --project-docs /path/to/your-project/docs \
  --vault-project-name your-project \
  --slug topic-v1 \
  --title "新算法/特征专题 V1"
```

将自动创建：
- `YYYY-MM-DD-topic-v1-design.md`
- `YYYY-MM-DD-topic-v1-benchmark.md`
- `YYYY-MM-DD-topic-v1-whiteboard.canvas`
- `assets/topic-v1/` 目录
