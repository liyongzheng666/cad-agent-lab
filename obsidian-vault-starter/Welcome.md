---
title: CAD-Agent-Lab 极简知识主库
type: index
status: active
tags:
  - obsidian
  - workflow
  - cad-agent-lab
---
# 👋 CAD-Agent-Lab 极简知识主库

这是一个遵循 **「独立代码库维护 `docs/` + 软链零拷贝聚合 + 四件套标准化沉淀」** 理念的极简 Obsidian 主库模板。

> [!TIP]
> **推荐外观与极简插件组合**
> - **主题**：`Baseline`（清爽现代，对表格、Callout、深浅色均极友好）
> - **核心插件**：仅需安装 `Dataview`（驱动 `Projects/_索引` 自动聚合）+ 可选 `Style Settings`

## 快速导航

- 📁 **项目活文档聚合看板** → [[Projects/_索引|打开项目索引]]
- 🧪 **示范项目（四件套样例）**：
  - [[Projects/example-project/2026-01-01-feature-design|工程设计与数学规格书样例]]
  - [[Projects/example-project/visual-progress-report|里程碑视觉进度看板样例]]
  - [[Projects/example-project/architecture-whiteboard.canvas|JSON Canvas 全景架构白板样例]]
- 📋 **标准模板库**：`Templates/`（Design Spec · Benchmark Report · Visual Progress · Daily Note）

## 挂载一个新研发项目（零拷贝实时同步）

无需复制任何文件，将代码仓的 `docs/` 直接软链进本库的 `Projects/` 即可：

```bash
./scripts/link-project-to-vault.sh /path/to/your-project/docs /path/to/this-vault your-project
```

此后在 IDE / AI Agent 中修改代码仓里的 Markdown 或 `.canvas` 白板，Obsidian 会**实时刷新**，同时所有文档依然受项目自身 Git 仓库版本控制。

## 5 阶段闭环回顾（F-O-D-I-K）

1. **Frame**：定义待验证假设、正向用例与护栏拒算用例（Guardrails）。
2. **Oracle**：通过 Tailscale + `solidworks` MCP 获取商业 CAD 真值数据与 STEP。
3. **Diff & Render**：量化体积/拓扑误差，在 Mac 侧统一视角渲染 2D/3D 对比图。
4. **Iterate**：迭代本地算法，确保正向全过 + 护栏 100% 拒算 + 历史 0 回归。
5. **Distill**：将规格书、对比报告、进度看板与 `.canvas` 白板固化进 `docs/`。
