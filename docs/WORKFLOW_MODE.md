# 5 阶段闭环工作模式 SOP（F-O-D-I-K Working Mode）

本文档定义了 **CAD-Agent-Lab** 的核心工作模式。它的目标不是“偶尔让 AI 调一次 SolidWorks”，而是把 **跨机实验 → 量化对比 → 算法迭代 → Obsidian 知识固化** 固化成一套可重复、可审计、可换机无缝衔接的标准作业程序（SOP）。

---

## 1. 工作模式总览

整个工作模式由 **3 个角色层** 与 **5 个强制闭环阶段（F-O-D-I-K）** 组成：

### 1.1 角色分工

| 角色层 | 承载实体 | 职责边界 |
| --- | --- | --- |
| **编排与决策层（Brain）** | Mac 本地 AI IDE（Antigravity / Claude Code / Codex）+ 人类工程师 | 提出假设、设计正交实验矩阵、编写代码、统筹多引擎对比、生成 Obsidian 知识资产 |
| **真值与算力层（Oracle）** | Windows 远程商业 CAD（SolidWorks `:7879` + Siemens NX `:7880` via Tailscale）+ 可选 Mac 本地内核（FreeCAD/OCCT、SolidCraft） | 提供无歧义的工业几何/参数真值，执行自动化建模、5 态诊断、内存级二分扫参、未裁剪片体尸检与导出 STEP |
| **知识与复盘层（Memory）** | 项目 `docs/` 目录 + 软链聚合的 Obsidian 活知识库 | 持久化数学推导、正反用例表、可视化图集与 JSON Canvas 架构白板，供人机长期复用 |

### 1.2 5 阶段闭环流转

```mermaid
flowchart LR
    P1["阶段 1 · Frame（问题定义与正交假设）"] --> P2["阶段 2 · Oracle（跨机 SW 真值取样）"]
    P2 --> P3["阶段 3 · Diff & Render（量化对比与统一出图）"]
    P3 --> P4["阶段 4 · Iterate（本地实现与回归门禁）"]
    P4 --> P5["阶段 5 · Distill（Obsidian 四件套沉淀）"]
    P5 -.->|"发现新边界 / 下一里程碑"| P1
```

---

## 2. 分阶段标准动作与门禁

### 阶段 1 · Frame（问题建模与正交假设设计）

**目标**：避免盲目试错，把模糊的工程直觉转化为**可证伪的假设**和**结构化测试矩阵**。

- **输入**：问题描述、现场截图/参考模型、待验证的几何或工程猜想。
- **标准动作**：
  1. 明确写出候选假设（如 `H1`, `H2`, ...）或设计边界，并找出能让各假设产生不同预测的**区分用例**。
  2. 将测试用例显式拆分为两类：
     - **正向用例（Positive Cases）**：期望成功求解且指标对齐真值的典型场景与边界场景。
     - **护栏用例（Guardrail / Negative Cases）**：期望被**干净拒绝**的退化/自交/越界场景（防止“静默破体”）。
  3. 约定统一量化指标（例如：体积误差 `ΔVol (mm³)`、表面积误差 `ΔArea (mm²)`、面/边拓扑数 `F/E`、`BOPCheck` 合法性）。
- **门禁（Exit Gate）**：测试用例清单（如 `cases.json`）已落盘，每条用例都有明确的期望结果（`expected_valid` / `expected_refused`）。

---

### 阶段 2 · Oracle（跨机 SolidWorks / Siemens NX 真值取样）

**目标**：通过 Tailscale + `solidworks` / `nx` MCP 稳定、可复现地获取商业 CAD 真值数据与标准化 5 态诊断。

- **标准动作**：
  1. **先探活再批量**：先调用 `version` 与 `list_documents` 确认远程 Worker 状态与当前会话无残留脏文档。
  2. **原子化执行与零残留回滚**：
     - **SolidWorks**：每条实验用例独立打开干净模型，测完指标或 `export_file(format="step")` 后，在 `finally` 中 `close_document(save=False)`；
     - **Siemens NX**：优先善用 `undo_mark`、`dry_run=true` 与单 RPC `bisect_edge_blend_radius` 做内存级极速回滚探测；遇到圆角拒算时可用 `create_face_blend(trim_option="no_trim")` + `export_file(include_sheets=true)` 导出未裁剪过渡片体定位失败根因；批次结束调用 `close_document(close_all=true)`。
  3. **增量落盘（断点续跑）**：批量扫描实验（>5 条用例）必须每完成一条立即追加写入 `JSONL`（如 `results_sw.jsonl` / `results_nx.jsonl`），支持 `--resume` 断点续跑，抵御网络波动或 Windows 偶发超时。
  4. **统一单位与脚本规范**：MCP 内置工具一律输入/输出 `mm` 与 `deg`；`solidworks.run_python` 严格遵守 `helpers["get0"]` 与米/弧度换算，`nx.run_python` 编辑特征/表达式后必须显式调用 `session.UpdateManager.DoUpdate(mark)` 并核对体积/面数。
- **门禁（Exit Gate）**：所有目标用例的真值数据（JSON/JSONL 或回传的 STEP 文件）已完整落盘到 Mac 本地项目目录。

---

### 阶段 3 · Diff & Render（量化对比与统一可视化渲染）

**目标**：用客观数据说话，用统一视角的视觉对比图快速定位微小几何差异。

- **标准动作**：
  1. **自动量化对比**：将本地引擎/自研方案与 SolidWorks 真值逐用例对齐，生成结构化统计（`MATCH` / `DIFF` / `BOTH-REFUSED` / `RESCUED`）。
  2. **Mac 侧统一渲染（防锁屏黑图）**：不强依赖 Windows `screenshot`（Windows 锁屏时 OpenGL 视图可能黑屏）；优先把 SW 导出的 STEP 拉回 Mac，与本地引擎产出用**完全一致的相机视角、配色与光照**并排渲染拼图（Before / After 或 Local vs SW）。
  3. **双图并重**：关键机制同时产出 **2D 数学/截面原理图**（标注公式、角度、自由度、护栏边界）与 **3D 实算结果拼图**，统一存放在 `docs/assets/<topic>/` 下，使用清晰语义命名（如 `fig1_v1_scenarios_3d.png`）。
- **门禁（Exit Gate）**：差异用例已精确定位到根因，核心对比图与统计表已生成。

---

### 阶段 4 · Iterate（本地实现、护栏加固与全量回归）

**目标**：确保改动不仅修通当前样例，而且不破坏历史能力、不放过退化边界。

- **标准动作**：
  1. 按「核心算法实现 → 护栏约束加固 → 边界单测」顺序迭代本地代码或参数模型。
  2. 每次迭代必须同时跑三套验证：
     - 本里程碑**正向用例**；
     - 本里程碑**护栏拒算用例**（确认越界时干净拒算而非静默破体）；
     - 历史里程碑**全量回归套件**（确认 `0 FAILED`）。
- **门禁（Exit Gate）**：正向用例全部达标、护栏 100% 命中、历史回归 0 失败。

---

### 阶段 5 · Distill（Obsidian 活文档与白板固化）

**目标**：**不产出 Obsidian 规范文档，里程碑不算完成！** 把一次性的工程突破固化为永久可查、可分享、可继续演进的结构化资产。

- **标准动作**（详见 [OBSIDIAN_OUTPUT_SPEC.md](./OBSIDIAN_OUTPUT_SPEC.md)）：
  1. **更新/生成设计规格书**（`docs/YYYY-MM-DD-<topic>-design.md`）：沉淀问题定义、数学推导（KaTeX）、架构决策与护栏清单。
  2. **更新/生成对比报告与视觉进度看板**（`docs/visual-progress-report.md` 或 `docs/benchmark-report.md`）：写入总进度表、实测指标与 `assets/` 相对路径图片嵌入。
  3. **更新/生成全景架构白板**（`docs/YYYY-MM-DD-<topic>-whiteboard.canvas`）：按 JSON Canvas 1.0 规范生成分组清晰、零重叠的空间白板，用 `group`、`text`、`file`、`edge` 串联痛点 → 原理 → 实现 → 实测图集。
  4. **清理临时垃圾**：临时脚本与中间输出留在 `scratch/` 或及时清理，确保挂入 Obsidian 的 `docs/` 目录始终清爽。
- **门禁（Exit Gate）**：在 Obsidian 主库打开 `Projects/_索引.md` 可实时看到最新文档；白板 `.canvas` JSON 合法、图片路径全部可渲染、无死链。

---

## 3. 两种典型运行节奏

并非每次任务都要写满全部 4 份文档，可按任务规模选择对应档位：

| 节奏档位 | 适用场景 | 执行的阶段 | 必需的 Obsidian 产出 |
| --- | --- | --- | --- |
| **轻量探索（Quick Probe, 15~30 min）** | 验证单个猜想、查一个 SW 行为、快速改尺寸导 STEP | Frame(简) → Oracle → Diff | 在 Daily Note 或专题设计书的「实验记录」节追加结论 + 1 张关键对比图 |
| **里程碑攻关（Milestone Loop, 半天~多天）** | 攻克一个算法/特征里程碑、跑完整正交 Benchmark | 完整 5 阶段 F-O-D-I-K | 设计规格书 + 量化对比/视觉进度看板 + `.canvas` 白板更新 + `assets/` 图集 |

---

## 4. 反模式清单（Anti-Patterns）

- ❌ **在聊天框里看一眼结果就结束**：不写进 `docs/`，三天后换对话/换 Mac 全部失忆。
- ❌ **把代码仓库和 Obsidian 笔记复制到两份目录**：必然导致双份漂移；必须坚持「项目内维护 `docs/` + 软链进 Obsidian `Projects/`」。
- ❌ **只测正向用例、不写护栏用例**：几何内核改动极易出现“不报错但破体”的静默灾难。
- ❌ **用 Windows 截屏替代 STEP 真值对比**：Windows 锁屏易截黑图，且像素对比无法替代 `ΔVol` / 拓扑面边数校验。
- ❌ **把真实 Tailscale IP 或 Token 写进文档/Git 仓库**：必须用 `config.json`（gitignore）与环境变量隔离敏感凭据。
