---
title: 示例项目：里程碑视觉进度看板
project: example-project
type: visual-progress
status: completed
milestone: ALL
created: 2026-01-01
updated: 2026-01-05
tags:
  - example
  - visual-report
  - kanban
---
# 示例项目：里程碑视觉进度看板

> [!TIP]
> - **全景白板**：[[Projects/example-project/architecture-whiteboard.canvas|打开 JSON Canvas 架构白板]]
> - **详细设计书**：[[Projects/example-project/2026-01-01-feature-design|悬崖边圆角溢出边界研究]]

---

## 总进度看板

| 里程碑 | 场景 / 能力 | 状态 | 自动化验证与 SW 对齐 | 核心实现与护栏 |
| :---: | --- | :---: | --- | --- |
| **V1** | 单段直壁与斜端面溢出圆角 | ✅ 已完成 | 正向 `12/12`（SW 对齐 $\le 0.005\ \text{mm}^3$） | 3 DOF 降阶解析解 + 基础护栏 |
| **V2** | 孔槽特征保留与护栏加固 | ✅ 已完成 | 正向 `10/10` + 护栏拒算 `6/6` | 净体求解 + 特征重切 + 零回归 |

---

## 一、V1 实测总结

- **验证方式**：通过 Tailscale + `solidworks` MCP 自动拉取 12 组 STEP 真值，在 Mac 侧统一计算 $\Delta\text{Vol}$ 与面/边数，全部 `MATCH`。
- **渲染规范**：真实项目中将 3D 并排拼图放入 `assets/v1/` 并用相对路径 `![V1 总览](assets/v1/fig1_v1_solved_3d.png)` 嵌入此处。

---

## 二、V2 实测总结

- **护栏验收**：6 组极端退化用例（掠射角、超底板半径、自交侧翼）全部精准拒算，无静默破体。
- **全量回归**：历史回归测试 `2/2 PASSED, 0 FAILED`。
