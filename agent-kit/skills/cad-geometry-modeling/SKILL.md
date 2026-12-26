---
name: cad-geometry-modeling
description: >-
  Unified geometric modeling and CAD kernel engineering skill hub (maintained in
  cad-agent-lab). Use whenever working on CAD/B-Rep/geometry kernel tasks:
  (1) generating or refactoring standalone offline HTML research reports,
  white-box kernel probe showcases, 2D/3D geometry anatomy comparators,
  multi-kernel benchmark dashboards, or intranet interactive workbenches;
  (2) running the 5-phase cross-kernel verification loop with remote SolidWorks
  and Siemens NX MCP over Tailscale and distilling Obsidian specs/whiteboards;
  (3) running solidified Siemens NX / Parasolid PK_DEBUG white-box probes
  (`PK_FACE_change` entry + depth-aware `tracking` + pre/post `ps_tag`/edge diff)
  to trace participating faces, tangent/blend recognition, and booleans;
  (4) running SolidWorks in-process white-box probes (`ISwAddin` `PK_DEBUG`
  recording with `transmit_parts`, 22-event `PartDoc` main-thread recorder,
  feature rollback `.x_b`/`.x_t` snapshots, and offline Parasolid trace parsing);
  (5) executing future modular geometric modeling SOPs registered under modules/.
---

# CAD Geometry Modeling — Unified Engineering Skill Hub

本 Skill 是面向 **CAD 几何建模内核研发、跨核对标验证与工程可视化沉淀** 的统一总入口，托管于 `cad-agent-lab/agent-kit/skills/cad-geometry-modeling/`。

采用 **Progressive Disclosure（渐进式按需加载）** 架构：触发本 Skill 后，先根据下方路由表确定本次任务命中的子模块，**仅读取对应的 `modules/*.md` 及所需 `references/` 文件**，不要一次性把无关模块全量读入上下文。

---

## 1. 模块路由表（按需加载）

| 编号 | 模块名称 | 模块文件 | 适用场景 / 触发信号 |
| :--- | :--- | :--- | :--- |
| **01** | **几何调研报告 HTML 风格与可视化规范** | [modules/01-html-research-report.md](./modules/01-html-research-report.md) | 编写或重构几何内核调研报告、白盒探针展示页、单一工况 2D/3D 解剖页、多核量化基准对比页、测试基准看板、算法完全指南或离线交互操作台 HTML |
| **02** | **跨核验证与 Obsidian 5 阶段闭环** | [modules/02-cross-kernel-obsidian-workflow.md](./modules/02-cross-kernel-obsidian-workflow.md) | 驱动远程 SolidWorks / Siemens NX MCP 采真值、执行 F-O-D-I-K 5 阶段闭环、导出 STEP 统一视角渲染、沉淀 Obsidian 设计书 / 报告 / JSON Canvas 1.0 白板 |
| **03** | **NX / Parasolid 白盒探针与 `PK_FACE_change` 溯源** | [modules/03-nx-pk-debug-whitebox-probe.md](./modules/03-nx-pk-debug-whitebox-probe.md) | 在 NX 上对移动面/偏置/替换面/相切面/圆角识别/布尔运算运行 3 通道 `PK_DEBUG` 白盒抓包，精确还原实际参与求交与修复的全部面清单 |
| **04** | **SolidWorks 进程内白盒探针（`PK_DEBUG` + 事件 + 快照）** | [modules/04-sw-pk-debug-whitebox-probe.md](./modules/04-sw-pk-debug-whitebox-probe.md) | 在 SolidWorks 上经进程内 `ISwAddin` 录制 `PK_DEBUG`（支持 `transmit_parts`）、捕获 22 项 `PartDoc` 主线程事件、导出特征回滚 `.x_b`/`.x_t` 并离线还原 Parasolid 调用链与拓扑差异 |
| **05+** | **后续几何建模子模块扩展位** | [modules/_MODULE_TEMPLATE.md](./modules/_MODULE_TEMPLATE.md) | 新增领域方法论（如拓扑选择器协议、圆角/倒角/阵列/抽壳/布尔专项排障、统一渲染出图、测试集自动化入库等）时，复制模板并登记到本表 |

> **组合使用原则**：例如「跑完 SolidWorks / NX 对比实验后生成离线 HTML 深度测评报告并沉淀到 Obsidian」时，可先后按需加载 `02` 与 `01` 两个模块协同执行。

---

## 2. 全局工程铁律（跨所有模块生效）

1. **真实内核数据铁律**：所有几何坐标、体积/面积差（`ΔVol` / `ΔArea`）、拓扑面边数（`F/E`）、三角网格与调用轨迹必须来自真实内核计算（OCCT / FreeCAD / SolidWorks / Siemens NX / Parasolid），严禁臆造坐标或用占位示意冒充实测结果。
2. **源码后缀脱敏红线**：面向任何文档、HTML 报告、SVG、图表与白板的交付输出，除明确归属 Open CASCADE（OCCT）或 FreeCAD 的源码文件外，**严禁泄露非豁免的私有 C/C++ 实现或头文件后缀**（全量正则 `\.[ch]pp` 忽略大小写，非豁免命中数必须为 `0`）。使用功能/算法语义名称替代未豁免文件名。
3. **凭据与环境脱敏**：绝不将真实 Tailscale IP、Bearer Token、内网主机名、个人邮箱或本地私钥写入任何跟踪文件、HTML 或脚本。
4. **自检闭环门禁**：交付前必须运行对应模块的自动化检查脚本（例如 HTML 报告必跑 `scripts/check_html_report.py`，JSON Canvas 必做 `json.loads()` 与零重叠校验）。

---

## 3. 配套脚本速查

| 脚本 | 路径 | 作用 |
| :--- | :--- | :--- |
| HTML 报告脚手架 | [scripts/scaffold_html_report.py](./scripts/scaffold_html_report.py) | 一键生成 4 种标准原型（白盒探针 / 2D-3D 工况解剖 / 工业测试看板 / 双色操作台）的离线单文件 HTML 骨架 |
| HTML 交付门禁检查 | [scripts/check_html_report.py](./scripts/check_html_report.py) | 自动校验源码后缀脱敏、敏感凭据、零外部 CDN、基础无障碍与 `file://` 离线可用性 |
| NX 白盒 3 通道探针 | [scripts/nx_pk_face_change_probe.py](./scripts/nx_pk_face_change_probe.py) | 固化 `PK_DEBUG` `PK_FACE_change` 入口 + 嵌套深度追踪出口 `tracking` + 前后全模型 `ps_tag`/边差集 3 通道抓包 |
| Parasolid 轨迹流式解析 | [scripts/pk_trace_parser.py](./scripts/pk_trace_parser.py) | 零依赖流式解析 `PK_DEBUG` XML/`.xml.gz`，折叠查询群、自动反译 PK 枚举并输出 `.calls.jsonl` / `.focus.json` / `.session.json` / `.report.md` |
| PK 枚举字典与 SDK 导入 | [scripts/pk_token_registry.py](./scripts/pk_token_registry.py) | 零依赖 Parasolid 数字 Token / `PK_ERROR_*` 符号反译字典，并支持后续一键导入官方 SDK 头文件升级全量映射 |
| 会话基线提取与跨宿主 Diff | [scripts/pk_session_diff.py](./scripts/pk_session_diff.py) | 零依赖提取 `PK_DEBUG` 头部 ~280–340 条 `PK_SESSION_set_*` 基线并输出跨宿主（SW vs NX）参数差异表 |
| Parasolid 内嵌快照提取 | [scripts/pk_trace_parts.py](./scripts/pk_trace_parts.py) | 零依赖提取 `transmit_parts=1` 轨迹中的 `plm:XTData` `.x_b`/`.x_t` 快照并按 SHA-1 去重 |
| XT `node_id` 几何导出 | [scripts/pk_model_dump.py](./scripts/pk_model_dump.py) | 解析 `.x_b`/`.x_t` 边面几何并映射 XT `node_id`（需可选依赖 `parasolid-kit`） |
| B-Rep 拓扑指纹自动对拍 | [scripts/pk_brep_oracle.py](./scripts/pk_brep_oracle.py) | 基于 `parasolid-kit` 提取变换无关 B-Rep 拓扑/几何指纹并自动对拍两个 `.x_b`/`.x_t` 模型差异 |
| 带注释 PK 调用链生成 | [scripts/pk_chain.py](./scripts/pk_chain.py) | 按 `funcIndex` 区间输出带几何标注与 PK 枚举反译的 `PK_*` 调用链 Markdown / JSON |
| `fix_blends` 进出模差异图 | [scripts/pk_fix_blends_io.py](./scripts/pk_fix_blends_io.py) | 对比 `PK_BODY_fix_blends` 前后 `.x_b` 边面变化并生成等轴测线框 SVG（需可选依赖 `parasolid-kit`） |

---

## 4. 如何向本大 Skill 持续扩展新子能力

以后每沉淀一个新的几何建模 Skill（不再新建散落的独立顶层 Skill），按以下 3 步统一并入本目录：

1. **新增模块文件**：复制 [modules/_MODULE_TEMPLATE.md](./modules/_MODULE_TEMPLATE.md) 为 `modules/<NN>-<topic-slug>.md`；重型参考代码、样式令牌或检查表放入 `references/<topic-slug>/`，可执行工具放入 `scripts/`。
2. **登记总路由**：在本 `SKILL.md` 的「1. 模块路由表」中新增一行，并在顶部 YAML `description` 中补充该能力的触发关键词（保持精炼，总长控制在 2–4 句以内）。
3. **提交同步**：提交并推送至 `cad-agent-lab` 仓库；凡通过 `./scripts/install-skills.sh`（默认软链模式）挂载的本机或其他 Mac，执行 `git pull` 后即自动生效，无需重新复制配置。
