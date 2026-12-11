---
title: "{{title}}"
project: "<project-name>"
type: visual-progress
status: in-progress
milestone: "ALL"
created: "{{date:YYYY-MM-DD}}"
updated: "{{date:YYYY-MM-DD}}"
tags:
  - visual-report
  - milestone
  - kanban
---
# {{title}}

> [!TIP]
> - **全景架构白板**：[[YYYY-MM-DD-<topic>-whiteboard.canvas|打开 Obsidian Canvas 白板]]
> - **可交互 3D 总装对比模型**（可选）：`../gallery/comparison_gallery.FCStd`

---

## 总进度看板

| 里程碑 | 场景 / 能力 | 状态 | 自动化验证与 SW 对齐结果 | 核心实现与护栏 |
| :---: | --- | :---: | --- | --- |
| **V1** | 核心基础场景 | ✅ 已完成 | 正向 `X/X`，SW 对齐 $\le 0.01\ \text{mm}^3$ | 核心算法 + 基础护栏 |
| **V2** | 扩展边界与特征保留 | 🚧 进行中 | 待验证 | 待补充 |

---

## 一、V1 实测效果总览

<!-- ![V1 实测效果总览](assets/<topic-slug>/fig1_v1_solved_3d.png) -->

- **覆盖范围**：列出已验证的几何构型与关键参数范围。
- **护栏与回归**：正向 `X/X`、护栏拒算 `Y/Y`、全量回归 `Z/Z PASSED, 0 FAILED`。

---

## 二、V2 实测效果总览

<!-- ![V2 实测效果总览](assets/<topic-slug>/fig2_v2_solved_3d.png) -->

- （按里程碑持续追加，每个里程碑保持「1 张高信息密度 3D/2D 总览图 + 3 行量化摘要」的清爽节奏。）
