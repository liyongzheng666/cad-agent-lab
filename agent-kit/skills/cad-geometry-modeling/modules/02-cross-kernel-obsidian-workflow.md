# 模块 02 · 跨核验证与 Obsidian 5 阶段闭环（F-O-D-I-K）

> 本模块整合自原 `cad-obsidian-workflow` Skill，纳入 `cad-geometry-modeling` 统一维护。当执行跨平台 CAD 验证（macOS AI + Tailscale + Windows SolidWorks / Siemens NX MCP）并将成果沉淀至项目 `docs/` 与 Obsidian 主库时加载本模块。

---

## Phase 1 — Frame（问题定义、假设与护栏矩阵）

1. 写清精确的几何/工程问题、边界条件与正交候选假设（`H1`, `H2`, ...）。
2. 设计显式测试矩阵（如 `cases.json`），必须同时包含两类用例：
   - **正向用例（Positive Cases）**：代表性的常规与边界几何配置，预期求解成功且对齐真值。
   - **护栏拒算用例（Guardrail / Negative Cases）**：退化、自交或越界几何配置，**必须干净拒算**，严禁静默产出非法拓扑。
3. 提前约定客观量化指标：`ΔVol`（`mm³`）、`ΔArea`（`mm²`）、面边拓扑数 `F/E`、`BOPCheck` 合法性。

---

## Phase 2 — Oracle（远程 SolidWorks / Siemens NX Tailscale 真值采样）

1. **先探活再批量**：先调用 `solidworks.version` / `nx.version` 与 `list_documents` 确认远程 Worker 正常且无残留脏文档。
   - 如需在 macOS 终端排查连通性，必须加 `curl --noproxy '*'`（如 `http://<WIN_TS_IP>:7879/health` 或 `:7880/health`），防止本机 HTTP 代理拦截 Tailscale `100.64.0.0/10` 网段。
2. **尊重单线程 STA / 主线程队列**：
   - 每条实验用例原子执行，必须在 `finally:` 中清理文档（`solidworks.close_document(save=False)` 或 `nx.close_document(close_all=True)`）。
   - Siemens NX 侧善用 `undo_mark`、`dry_run=true` 与单 RPC `bisect_edge_blend_radius` 做内存级极速扫参；遇到圆角拒算可用 `create_face_blend(trim_option="no_trim")` + `export_file(include_sheets=true)` 分离曲面求解与裁剪/封口失败。
   - 批量实验（>5 条用例）必须每条完成即追加写入 `.jsonl` 并支持 `--resume` 断点续跑。
   - 使用 `open_file(local_path=...)` 上传本地模型时采用唯一文件名，避免多台 Mac 共享同一台 Windows 主机时冲突。
3. **远程 `run_python` 引擎铁律**：
   - **SolidWorks（`solidworks.run_python`）**：
     - 无参 COM 方法/属性统一通过 `helpers["get0"](obj, "AttrName")` 访问，避免 `pywin32` 晚绑定调用异常；
     - `ByRef` 输出参数使用 `helpers["byref_i4"](0)` 传入并用 `helpers["byref_val"](ref)` 读取；
     - 禁止硬编码英文基准面名（如 `Front Plane`），按 1-based `RefPlane` 特征顺序（1=Front, 2=Top, 3=Right）兜底以兼容中文/多语言界面；
     - 原生 COM API 显式用 `helpers["mm_to_m"]` / `helpers["m_to_mm"]` 及角度/弧度换算。
   - **Siemens NX（`nx.run_python`）**：
     - 修改特征或表达式后**必须调用 `session.UpdateManager.DoUpdate(mark)`**，并核对体积/面数变化后再采信指标；
     - 所有 Builder 必须在 `finally:` 中调用 `builder.Destroy()`，防止常驻无头守护进程句柄泄漏。

---

## Phase 3 — Diff & Render（量化对比与统一渲染）

1. 计算客观对标状态（`MATCH`、`DIFF`、`BOTH-REFUSED`、`LOCAL-RESCUED`），对齐本地内核与商业真值。
2. 优先导出 STEP（`export_file(format="step", local_path=...)`）回传至 macOS，在本地用完全一致的相机视角、配色与光照渲染 2D/3D 对比拼图，不强依赖 Windows `screenshot`（Windows 锁屏易出黑帧）。
3. 最终图集统一保存于 `docs/assets/<topic-slug>/`，采用清晰语义命名（如 `fig1_<module>_math_2d.png`、`fig2_<module>_solved_3d.png`）。

---

## Phase 4 — Iterate（本地实现与回归门禁）

1. 实现或迭代本地几何算法，并显式补齐护栏拒算逻辑。
2. 必须同时满足以下三项门禁才可宣告里程碑通过：
   - 本里程碑正向用例全部达标；
   - 护栏拒算用例 100% 干净拒算；
   - 历史全量回归测试套件 `0 FAILED`。

---

## Phase 5 — Distill（Obsidian 四件套与可选 HTML 调研报告沉淀）

绝不让里程碑结论滞留在聊天记录或临时目录。统一写回项目仓库的 `docs/` 目录（通过软链挂载至 Obsidian Vault 的 `Projects/<vault-project-name>/`）：

1. **设计规格书（Design Spec）**（`docs/YYYY-MM-DD-<slug>-design.md`）：
   - 标准 YAML frontmatter（`title`, `project`, `type: design-spec`, `status`, `milestone`, `created`, `updated`, `tags`）；
   - Obsidian Callouts（`> [!NOTE]`, `> [!TIP]`, `> [!IMPORTANT]`, `> [!WARNING]`）、带显式单位的 KaTeX 方程、护栏表、以及相对路径图片引用 `![图注](assets/<slug>/fig.png)`。
2. **量化对比报告（Benchmark Parity Report）**（`docs/YYYY-MM-DD-<slug>-benchmark.md` 或 `benchmark-report.md`）：
   - 分组总览表、假设证伪表（附首个反例）、逐用例对齐表（`ΔVol`、`F/E`、状态）。
3. **视觉进度看板（Visual Progress Dashboard）**（`docs/visual-progress-report.md`）：
   - 顶部里程碑看板表 + 各阶段展示图与精炼量化要点。
4. **JSON Canvas 1.0 全景白板**（`docs/YYYY-MM-DD-<slug>-whiteboard.canvas`）：
   - 顶部总览横幅（`color: "5"`）+ 自左向右分组（`1`=痛点、`2`=护栏、`3`=真值/对比、`4`=方案、`5`=总结）+ 带标签连线 `edges`；
   - 组内边距与卡片间距 `>= 40px`，分组走廊 `>= 120px`，零重叠；
   - **关键红线**：Canvas 中所有 `file` 节点路径必须相对于 **Obsidian Vault 根目录**（如 `Projects/<vault-project-name>/assets/<slug>/fig1.png`），严禁写成相对 `.canvas` 文件的路径；
   - 交付前必须通过 `json.loads()` 与边界框零重叠校验。
5. **可选 · 离线交互 HTML 深度报告**：若该里程碑需要对外展示、多视口 3D/2D 交互拆解或手机端离线分享，按 [01-html-research-report.md](./01-html-research-report.md) 同步生成 `docs/<slug>.html` 并通过 `check_html_report.py` 门禁。

---

## 安全与合规红线

- 绝不将真实 Tailscale IP、个人邮箱或 Bearer Token 写入版本库文档或源码。
- 始终保持 `solidworks_mcp/config.json`、`nx_mcp/config.json` 与 `worker_token.txt` 处于 gitignore 状态。
- 遵守全局源码后缀脱敏红线（非 OCCT / FreeCAD 豁免的 `\.[ch]pp` 命中数为 `0`）。
