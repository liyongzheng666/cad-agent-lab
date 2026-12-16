# AGENTS.md — 跨机 CAD 验证与 Obsidian 活文档工作契约

> 将本文件复制为研发项目根目录的 `AGENTS.md`（Claude Code 可另建软链 `CLAUDE.md -> AGENTS.md`），并填写下方「项目上下文」。

## 0. 项目上下文（请按实际项目填写）

- **项目名称**：`<your-project-name>`
- **本地主引擎 / 测试入口**：`<e.g. FreeCAD / OCCT / pytest / python3 run_tests.py>`
- **远程商业真值（Oracle）**：`solidworks` MCP（`:7879`）与/或 `nx` MCP（`:7880`）（Windows via Tailscale）
- **Obsidian 文档目录**：`docs/`（软链至 Obsidian Vault 的 `Projects/<vault-project-name>/`）

---

## 1. 强制工作模式：5 阶段闭环（F-O-D-I-K）

所有重要研发里程碑与跨核对照任务必须遵循以下闭环：

1. **Frame（建模与假设）**：写清待证伪假设与正交测试矩阵，同时包含**正向用例**与**护栏拒算用例（Guardrails）**，拒绝只测正向。
2. **Oracle（远程 SW 真值）**：先调用 `solidworks.version` 与 `solidworks.list_documents` 探活；批量实验必须原子化并在 `finally` 中 `close_document(save=False)`；>5 条用例必须逐条增量写入 `.jsonl` 支持 `--resume`。
3. **Diff & Render（量化与渲染）**：用客观指标（体积误差 `ΔVol`、表面积误差、拓扑 `F/E`、`BOPCheck`）对齐真值；视觉对比优先导出 STEP 到 Mac 本地统一视角渲染，不依赖 Windows 锁屏截图。
4. **Iterate（迭代与回归）**：代码/模型修改后必须同时验证本里程碑正向、护栏拒算与历史全量回归（`0 FAILED`）。
5. **Distill（Obsidian 固化）**：里程碑完成前**必须**同步更新 `docs/` 下的标准化 Obsidian 产物，否则里程碑不算结束。

---

## 2. 远程 SolidWorks / Siemens NX MCP 调用规范

- MCP 内置工具线性单位统一为 **`mm`**，角度为 **`deg`**。
- 使用 `solidworks.run_python` 编写远程 COM 脚本时必须遵守 4 条铁律：
  1. 无参 COM 方法/属性一律通过 `helpers["get0"](obj, "AttrName")` 访问，避免晚绑定 `'bool'/'str'/'float' object is not callable`；
  2. COM `ByRef` 输出参数必须用 `helpers["byref_i4"](0)` 传入并用 `helpers["byref_val"](ref)` 读取；
  3. 不硬编码英文基准面名（如 `Front Plane`），优先按 `RefPlane` 顺序（1=Front, 2=Top, 3=Right）兜底以兼容中文/多语言 SW；
  4. 原生 COM API 使用米和弧度，显式通过 `helpers["mm_to_m"]` / `helpers["m_to_mm"]` 换算。
- 使用 `nx` MCP（无头 B2 / GUI B1）时必须遵守 3 条铁律：
  1. 临界半径探测优先用单 RPC `bisect_edge_blend_radius` 或 `undo_mark` 内存回滚，减少跨机往返；圆角拒算尸检可用 `create_face_blend(trim_option="no_trim")` + `export_file(include_sheets=true)`；
  2. 在 `nx.run_python` 中每次修改特征或参数后，**必须显式调用 `session.UpdateManager.DoUpdate(mark)`** 并核对体积/面数变化；所有 Builder 在 `finally:` 中 `Destroy()`；
  3. 批次结束后调用 `close_document(close_all=true)` 释放内存并触发暂存目录清理。
- 手动终端验证 Worker 网络时必须带 `curl --noproxy '*'`（`:7879/health` 或 `:7880/health`），避免被本机 HTTP 代理拦截 Tailscale `100.64.0.0/10` 网段。

---

## 3. Obsidian 活文档输出契约

所有沉淀到 `docs/` 的文档必须满足：

1. **标准 Frontmatter**：包含 `title`、`project`、`type`（`design-spec` / `benchmark-report` / `visual-progress`）、`status`、`milestone`、`created`、`updated`、`tags`。
2. **标准排版**：善用 Obsidian Callout（`> [!NOTE]` / `> [!TIP]` / `> [!IMPORTANT]` / `> [!WARNING]`）与 KaTeX 数学公式；表格中标明单位。
3. **静态资源规范**：所有图片/对比图放入 `docs/assets/<topic-slug>/`，Markdown 一律使用相对路径 `![图注](assets/<topic-slug>/figX.png)`，禁止引用 `/tmp` 或绝对路径。
4. **JSON Canvas 1.0 白板规范**：
   - 使用清晰的 `group` / `text` / `file` / `edges` 分区；卡片间至少留 `40px` 间距，Group 间至少留 `120px` 通道，保证零重叠；
   - **`file` 节点路径必须相对于 Obsidian Vault 根目录**（如 `Projects/<vault-project-name>/assets/<topic-slug>/fig1.png`），禁止写成相对 `.canvas` 的路径。
5. **环境整洁**：临时草稿脚本与中间缓存放在 `scratch/` 或 `tmp/`（已 gitignore），不污染 `docs/`。

---

## 4. 安全红线

- 绝不将包含真实 Tailscale IP、邮箱、Bearer Token 的 `config.json` 或 `worker_token.txt` 提交至 Git 或写入公开文档。
