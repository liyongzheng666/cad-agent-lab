---
title: 示例：悬崖边圆角溢出边界研究与跨核验证
project: example-project
type: design-spec
status: completed
milestone: V1
created: 2026-01-01
updated: 2026-01-05
tags:
  - example
  - cad
  - solidworks-oracle
---
# 示例：悬崖边圆角溢出边界研究与跨核验证

> [!NOTE]
> 这是一份用于展示 **CAD-Agent-Lab** 标准文档风格的示范规格书（可直接参照其结构创建你自己的专题文档）。所有线性尺寸单位为 $\text{mm}$，角度单位为 $^\circ$。

## 1. 工程痛点

在两面夹角为 $\alpha$ 的经典双切圆角中，自由滚球切距满足：

$$
d_{\text{free}} = R \tan\!\left(\frac{\alpha}{2}\right)
$$

当直角台阶（$\alpha = 90^\circ$）的圆角半径 $R$ 大于立壁高度 $H$ 时，经典双 $G^1$ 相切约束要求的上切点会越过顶棱落入空气中，常规滚球算法直接失效。

## 2. 自由度守恒与降阶思路

在垂直脊线的 2D 截面内，唯一确定一段圆弧需要 **3 个自由度（DOF）**：$(y_c, z_c, R)$。

| 约束项 | 经典双切（$R \le H$） | 过边扫描圆角（$R > H$） | 消耗 DOF |
| --- | --- | --- | :---: |
| 圆角半径 | 给定 $R$ | 给定 $R$ | 1 |
| 底面 $S_2$ | $G^1$ 相切 | $G^1$ 相切 | 1 |
| 顶棱 / 立壁 | 与立壁 $S_1$ $G^1$ 相切（越界失效） | **$G^0$ 过顶棱边界点 $P_1$** | 1 |

将越界的 $G^1$ 切点降阶为过顶棱的 $G^0$ 约束后，在 $0 < H < 2R$ 区间内存在唯一解析圆弧。

## 3. 跨引擎真值验证方案（Mac ↔ Tailscale ↔ Windows SW）

1. 通过 `solidworks` MCP 批量构建不同高度 $H$、半径 $R$、溢出模式（`default` / `keep_edge` / `keep_surface`）的零件并导出 STEP。
2. 将 STEP 拉回 Mac 本地内核计算体积差 $\Delta\text{Vol}$ 与面/边拓扑一致性，并以统一相机视角输出 3D 并排渲染图。
3. 针对越界/自交构型建立护栏拒算表（见下表）。

## 4. 硬护栏约束清单（示例）

| 编号 | 护栏项 | 判定阈值 | 期望动作 | 负向用例 |
| :---: | --- | --- | --- | --- |
| G1 | 高度越界 | $H \ge 2R$ 或 $H \le 0$ | 干净拒算 | `NEG_01_HeightLimit` |
| G2 | 掠射角下限 | 端壁与圆柱母线夹角 $< 5^\circ$ | 干净拒算 | `NEG_02_GrazingAngle` |

> [!TIP]
> 对应总览与架构白板见：[[Projects/example-project/visual-progress-report|里程碑视觉进度看板]] 与 [[Projects/example-project/architecture-whiteboard.canvas|全景架构白板]]。
