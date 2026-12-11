---
title: "{{title}}"
project: "<project-name>"
type: benchmark-report
status: draft
milestone: "V1"
created: "{{date:YYYY-MM-DD}}"
updated: "{{date:YYYY-MM-DD}}"
tags:
  - benchmark
  - solidworks-oracle
  - parity
---
# {{title}}

> [!TIP]
> **复现入口**：
> - 用例定义：`cases.json`
> - 本地引擎运行：`python3 run_local_benchmark.py`
> - 远程 SolidWorks Oracle 运行：`python3 run_sw_benchmark.py --resume`
> - 对比汇总：`python3 analyze_compare.py`

## 1. 实验摘要

- **总用例数**：`N`（Tier 1: `a`，Tier 2: `b`，Guardrails: `c`）
- **本地引擎**：`<Engine Name & Version>`
- **真值参考（Oracle）**：`SolidWorks <Version> (Parasolid)` via Tailscale MCP
- **核心结论**：`MATCH = X/Y`，`BOTH-REFUSED = M`，`LOCAL-RESCUED = K`，`DIFF = D`

---

## 2. 分组总览

| 分组 | 用例数 | 本地通过 / 期望有效 | 本地拒算 / 期望拒算 | 最大体积误差 ($\text{mm}^3$) | SW 完成数 |
| --- | ---: | :---: | :---: | ---: | ---: |
| `G0_Baseline` | 0 | 0/0 | 0/0 | 0.0000 | 0/0 |
| `G1_Boundaries` | 0 | 0/0 | 0/0 | 0.0000 | 0/0 |
| `G2_Guardrails` | 0 | 0/0 | 0/0 | — | 0/0 |

---

## 3. 假设证伪与分离矩阵

| 候选假设 | 精确命中数 | 总有效用例 | 准确率 | 首个反例（Counterexample） |
| --- | ---: | ---: | ---: | --- |
| `H1` | 0 | 0 | 0.0% | `CASE_ID`（pred=..., sw=...） |
| `H2` | 0 | 0 | 0.0% | `CASE_ID`（pred=..., sw=...） |

> [!NOTE]
> 任何两个候选假设之间都应至少有 1 组可区分预测的正交用例，避免得出伪结论。

---

## 4. 逐用例对照表（Local vs SolidWorks Oracle）

| Case ID | 模式 | Local 关键指标 | SW 关键指标 | $\Delta\text{Vol}\ (\text{mm}^3)$ | Local `F/E` | SW `F/E` | 结论 |
| --- | --- | ---: | ---: | ---: | :---: | :---: | :---: |
| `G0_01` | `default` | 0.0 | 0.0 | 0.0000 | 0/0 | 0/0 | `MATCH` |

---

## 5. 差异用例根因分析与视觉证据

<!-- ![差异对比图](assets/<topic-slug>/fig_diff_3d.png) -->

- **`CASE_ID`**：简述差异现象、几何根因及后续决策（修复对齐 / 保留更优策略）。
