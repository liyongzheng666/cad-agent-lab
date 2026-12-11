---
title: "{{title}}"
project: "<project-name>"
type: design-spec
status: draft
milestone: "V1"
created: "{{date:YYYY-MM-DD}}"
updated: "{{date:YYYY-MM-DD}}"
tags:
  - cad
  - design-spec
  - solidworks-oracle
---
# {{title}}

> [!NOTE]
> **单位与坐标约定**：本文所有线性尺寸/坐标均采用 $\text{mm}$，角度采用 $^\circ$（度），体积采用 $\text{mm}^3$。涉及远程 SolidWorks 原生 COM 调用处会显式标注单位换算。

---

## 1. 问题定义与工程痛点

- **触发场景**：描述实际工程或几何失效案例（附最小复现参数）。
- **现有方案为何失效**：说明原生内核/既有实现遇到的奇点、退化或边界限制。
- **目标范围（In Scope / Out of Scope）**：明确本里程碑解决与暂不解决的边界。

---

## 2. 数学原理与几何推导

### 2.1 自由度分析（DOF）与约束方程

$$
d_{\text{free}} = R \tan\!\left(\frac{\alpha}{2}\right)
$$

（在此补充截面推导、解析解或数值求解步骤，并嵌入 2D 原理图：）

<!-- ![2D 截面与数学标注](assets/<topic-slug>/fig1_math_2d.png) -->

### 2.2 与商业真值（SolidWorks Oracle）的行为对齐

- **对齐维度**：拓扑面/边数（`F/E`）、体积误差（`ΔVol`）、表面积误差（`ΔArea`）、溢出行为（`default` / `keep_edge` / `keep_surface`）。
- **差异说明**：若刻意在极端边界采用更稳健的策略，需在此注明原因与数据依据。

---

## 3. 核心算法与架构流水线

```mermaid
flowchart LR
    A["1. 候选识别与分类"] --> B["2. 护栏校验（Guardrails）"]
    B -->|"不满足硬约束"| Reject["干净拒算并回退"]
    B -->|"全部通过"| C["3. 核心几何求解"]
    C --> D["4. 拓扑缝合与有效性校验"]
```

- **关键模块与文件**：列出涉及修改的源码文件、函数名与数据契约。
- **ABI / 兼容性影响**：是否改动公共接口或存储格式。

---

## 4. 硬护栏约束清单（Guardrails）

> [!IMPORTANT]
> 每一条护栏都必须有对应的**负向拒算测试用例**，绝不允许静默产生非法拓扑或自交实体。

| 编号 | 护栏名称 | 判定条件 | 预期行为 | 对应负向用例 ID |
| :---: | --- | --- | --- | --- |
| G1 | 最小夹角下限 | $\theta < 5^\circ$ | 干净拒算 | `NEG_01` |
| G2 | 几何自交/碰撞 | 净空 $< \varepsilon$ | 干净拒算 | `NEG_02` |

---

## 5. 验证矩阵与验收门禁

- [ ] 正向用例：`X / X` 通过，`valid=True`、`BOPCheck=True`
- [ ] SolidWorks Oracle 对齐：体积误差 $\le 0.10\ \text{mm}^3$，拓扑面数对齐
- [ ] 护栏拒算用例：`Y / Y` 精准拒算
- [ ] 历史全量回归：`Z / Z PASSED, 0 FAILED`
- [ ] 同步更新 `visual-progress-report.md` 与全景 `.canvas` 白板
