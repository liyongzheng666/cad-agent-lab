#!/usr/bin/env python3
"""Scaffold standardized Obsidian 4-artifact outputs (Design Spec, Benchmark Report,
Visual Progress Kanban, and JSON Canvas 1.0 Whiteboard) inside a project's docs/ folder.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys


def _write_if_needed(path: str, content: str, force: bool) -> str:
    if os.path.exists(path) and not force:
        return "skipped (exists)"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
    return "created"


def build_design_spec(title: str, project: str, slug: str, milestone: str, today: str) -> str:
    return f"""---
title: "{title} — 工程设计与数学规格"
project: "{project}"
type: design-spec
status: draft
milestone: "{milestone}"
created: "{today}"
updated: "{today}"
tags:
  - cad
  - design-spec
  - {slug}
---
# {title} — 工程设计与数学规格

> [!NOTE]
> **单位约定**：线性尺寸与坐标单位为 $\\text{{mm}}$，角度单位为 $^\\circ$，体积单位为 $\\text{{mm}}^3$。

## 1. 问题定义与工程痛点

- **目标场景**：（描述本专题要攻克的几何/工程场景）
- **失效机理**：（说明原生方案或既有实现的奇点与退化原因）
- **范围边界**：明确 In Scope 与 Out of Scope。

## 2. 数学原理与推导

<!-- 在此补充解析推导与公式，并将 2D 原理图存入 assets/{slug}/ -->
<!-- ![2D 数学原理图](assets/{slug}/fig1_math_2d.png) -->

## 3. 跨引擎真值验证方案（Mac ↔ SolidWorks Oracle）

- 正交用例文件：`cases.json`
- 远程 SW 采样脚本：`run_sw_benchmark.py --resume`
- 对比指标：$\\Delta\\text{{Vol}}$、$\\Delta\\text{{Area}}$、拓扑 `F/E`、`BOPCheck`

## 4. 硬护栏约束清单（Guardrails）

| 编号 | 护栏名称 | 判定条件 | 预期行为 | 负向用例 ID |
| :---: | --- | --- | --- | --- |
| G1 | 待补充 | 待补充 | 干净拒算 | `NEG_01` |

## 5. 验收门禁

- [ ] 正向用例全部通过且对齐 SolidWorks Oracle
- [ ] 护栏用例 100% 精准拒算（无静默破体）
- [ ] 历史回归测试 `0 FAILED`
- [ ] 更新 `visual-progress-report.md` 与 `{today}-{slug}-whiteboard.canvas`
"""


def build_benchmark_report(title: str, project: str, slug: str, milestone: str, today: str) -> str:
    return f"""---
title: "{title} — 跨引擎量化对比报告"
project: "{project}"
type: benchmark-report
status: draft
milestone: "{milestone}"
created: "{today}"
updated: "{today}"
tags:
  - benchmark
  - solidworks-oracle
  - {slug}
---
# {title} — 跨引擎量化对比报告

## 1. 实验概览

- **总用例数**：`0`
- **本地引擎**：`<Local Engine>`
- **真值参考**：`SolidWorks (Parasolid)` via Tailscale MCP
- **对齐结论**：`MATCH = 0/0`，`BOTH-REFUSED = 0`，`DIFF = 0`

## 2. 分组统计

| 分组 | 用例数 | 本地通过 / 期望有效 | 本地拒算 / 期望拒算 | 最大 $\\Delta\\text{{Vol}}$ ($\\text{{mm}}^3$) | SW 完成 |
| --- | ---: | :---: | :---: | ---: | ---: |
| `G0_Baseline` | 0 | 0/0 | 0/0 | 0.0000 | 0/0 |

## 3. 逐用例对照表

| Case ID | 模式 | Local 指标 | SW 指标 | $\\Delta\\text{{Vol}}$ ($\\text{{mm}}^3$) | Local `F/E` | SW `F/E` | 结论 |
| --- | --- | ---: | ---: | ---: | :---: | :---: | :---: |
| `G0_01` | `default` | 0.0 | 0.0 | 0.0000 | 0/0 | 0/0 | `PENDING` |

## 4. 视觉证据与差异根因

<!-- ![3D 并排对比图](assets/{slug}/fig2_solved_3d.png) -->
"""


def build_visual_progress(project: str, slug: str, title: str, milestone: str, today: str) -> str:
    return f"""---
title: "{project} 里程碑视觉进度看板"
project: "{project}"
type: visual-progress
status: in-progress
milestone: "ALL"
created: "{today}"
updated: "{today}"
tags:
  - visual-report
  - kanban
---
# {project} 里程碑视觉进度看板

> [!TIP]
> - **全景架构白板**：[[Projects/{project}/{today}-{slug}-whiteboard.canvas|打开 Canvas 白板]]

## 总进度看板

| 里程碑 | 场景 / 能力 | 状态 | 自动化验证与 SW 对齐 | 核心实现与护栏 |
| :---: | --- | :---: | --- | --- |
| **{milestone}** | {title} | 🚧 进行中 | 待验证 | 待补充 |

---

## 一、{milestone} 实测效果总览（{title}）

<!-- ![{milestone} 实测总览](assets/{slug}/fig2_solved_3d.png) -->

- **覆盖场景**：待补充
- **验收状态**：待补充
"""


def build_canvas(title: str, vault_project: str, slug: str, milestone: str, today: str) -> str:
    vault_asset_hint = f"Projects/{vault_project}/assets/{slug}/fig1_math_2d.png"
    canvas = {
        "nodes": [
            {
                "id": "banner",
                "type": "text",
                "text": (
                    f"# {title} — 全景架构白板（{milestone}）\n"
                    f"**项目：`{vault_project}` · 创建日期：`{today}` · F-O-D-I-K 闭环**\n"
                    f"`Frame` -> `SolidWorks Oracle` -> `Diff & Render` -> `Iterate` -> `Obsidian Distill`"
                ),
                "x": 0,
                "y": -220,
                "width": 2080,
                "height": 140,
                "color": "5",
            },
            {
                "id": "g_problem",
                "type": "group",
                "label": "一、问题定义与护栏边界（Frame）",
                "x": 0,
                "y": 0,
                "width": 600,
                "height": 520,
                "color": "1",
            },
            {
                "id": "n_pain",
                "type": "text",
                "text": "### 1. 痛点与数学边界\n- 待补充核心失效场景与边界条件\n- 在此写入关键公式",
                "x": 40,
                "y": 60,
                "width": 520,
                "height": 190,
                "color": "1",
            },
            {
                "id": "n_guard",
                "type": "text",
                "text": "### 2. 硬护栏与正交用例\n- 正向用例：待补充\n- 护栏拒算用例：待补充",
                "x": 40,
                "y": 290,
                "width": 520,
                "height": 190,
                "color": "2",
            },
            {
                "id": "g_oracle",
                "type": "group",
                "label": "二、跨机真值与算法实现（Oracle & Iterate）",
                "x": 740,
                "y": 0,
                "width": 600,
                "height": 520,
                "color": "3",
            },
            {
                "id": "n_sw",
                "type": "text",
                "text": "### 3. SolidWorks Oracle 真值对比\n- 通过 Tailscale + `solidworks` MCP 批量导出 STEP\n- 指标：`ΔVol` / 拓扑 `F/E`",
                "x": 780,
                "y": 60,
                "width": 520,
                "height": 190,
                "color": "3",
            },
            {
                "id": "n_impl",
                "type": "text",
                "text": "### 4. 本地算法实现与回归\n- 核心模块与修改点\n- 历史全量回归：`0 FAILED`",
                "x": 780,
                "y": 290,
                "width": 520,
                "height": 190,
                "color": "4",
            },
            {
                "id": "g_results",
                "type": "group",
                "label": "三、实测图集与验收结论（Distill）",
                "x": 1480,
                "y": 0,
                "width": 600,
                "height": 520,
                "color": "5",
            },
            {
                "id": "n_assets",
                "type": "text",
                "text": (
                    "### 5. 图集挂载提示\n"
                    "生成图片后可在此新增 `type: \"file\"` 节点，路径务必使用 **Vault 相对路径**：\n"
                    f"`{vault_asset_hint}`"
                ),
                "x": 1520,
                "y": 60,
                "width": 520,
                "height": 190,
                "color": "5",
            },
            {
                "id": "n_summary",
                "type": "text",
                "text": f"### 6. 里程碑 {milestone} 验收结论\n- 正向通过率：待更新\n- 护栏拒算率：待更新\n- 关联文档：`{today}-{slug}-design.md`",
                "x": 1520,
                "y": 290,
                "width": 520,
                "height": 190,
                "color": "4",
            },
        ],
        "edges": [
            {
                "id": "e_1_2",
                "fromNode": "g_problem",
                "fromSide": "right",
                "toNode": "g_oracle",
                "toSide": "left",
                "label": "正交用例 + 护栏约束",
                "color": "3",
            },
            {
                "id": "e_2_3",
                "fromNode": "g_oracle",
                "fromSide": "right",
                "toNode": "g_results",
                "toSide": "left",
                "label": "通过全量回归 -> 知识固化",
                "color": "4",
            },
        ],
    }
    return json.dumps(canvas, indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Scaffold Obsidian Design Spec, Benchmark Report, Visual Progress, and JSON Canvas whiteboard."
    )
    parser.add_argument("--project-docs", required=True, help="Path to the project's docs/ directory.")
    parser.add_argument(
        "--vault-project-name",
        required=True,
        help="Folder/symlink name under Obsidian Vault's Projects/ directory (used for Canvas file paths).",
    )
    parser.add_argument("--slug", required=True, help="Short URL/file-safe topic slug (e.g. cliff-fillet-v1).")
    parser.add_argument("--title", required=True, help="Human-readable topic title.")
    parser.add_argument("--milestone", default="V1", help="Milestone label (default: V1).")
    parser.add_argument("--date", default=dt.date.today().isoformat(), help="ISO date prefix YYYY-MM-DD.")
    parser.add_argument("--force", action="store_true", help="Overwrite existing files.")
    args = parser.parse_args()

    docs_dir = os.path.abspath(os.path.expanduser(args.project_docs))
    assets_dir = os.path.join(docs_dir, "assets", args.slug)
    os.makedirs(assets_dir, exist_ok=True)

    design_path = os.path.join(docs_dir, f"{args.date}-{args.slug}-design.md")
    bench_path = os.path.join(docs_dir, f"{args.date}-{args.slug}-benchmark.md")
    canvas_path = os.path.join(docs_dir, f"{args.date}-{args.slug}-whiteboard.canvas")
    progress_path = os.path.join(docs_dir, "visual-progress-report.md")

    outputs = [
        (design_path, build_design_spec(args.title, args.vault_project_name, args.slug, args.milestone, args.date)),
        (bench_path, build_benchmark_report(args.title, args.vault_project_name, args.slug, args.milestone, args.date)),
        (canvas_path, build_canvas(args.title, args.vault_project_name, args.slug, args.milestone, args.date)),
        (progress_path, build_visual_progress(args.vault_project_name, args.slug, args.title, args.milestone, args.date)),
    ]

    print(f"[Assets dir] {assets_dir}")
    for path, content in outputs:
        status = _write_if_needed(path, content, args.force)
        print(f"[{status:16s}] {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
