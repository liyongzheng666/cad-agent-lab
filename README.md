# CAD-Agent-Lab: Tailscale + SolidWorks / Siemens NX MCP + Obsidian 闭环研发工作流

> **一套经过真实几何内核攻关实战验证的跨平台 AI 工程研发工作模式**：  
> **Mac AI 编排大脑** + **Tailscale 加密内网** + **Windows SolidWorks COM / Siemens NX 无头双真值节点** + **Obsidian 活文档与白板知识库** + **Agent Skill 规则固化**。

[English Documentation (README_EN.md)](./README_EN.md) · [更新说明 (CHANGELOG.md)](./CHANGELOG.md) · [5 阶段工作模式 SOP](./docs/WORKFLOW_MODE.md) · [Obsidian 输出规范](./docs/OBSIDIAN_OUTPUT_SPEC.md) · [Tailscale 架构与避坑](./docs/ARCHITECTURE_AND_SETUP.md) · [多客户端 MCP 配置](./docs/MULTI_CLIENT_MCP.md) · [安全策略](./SECURITY.md)

---

## 为什么做这个项目？

在 CAD 几何内核、工业建模算法或跨平台机械自动化研发中，工程师经常面临三个现实割裂：

1. **开发环境与商业 CAD 割裂**：日常写 C++/Python 与运行 AI Coding Agent 偏好 macOS（或 Linux），但工业界真值标杆（如 SolidWorks、Siemens NX / Parasolid）只跑在 Windows 工作站上。
2. **实验过程与知识沉淀割裂**：AI 跑完几十组参数验证、生成一堆截图和 JSON 日志后，成果散落在临时目录和聊天记录里，隔两周自己都难以复盘。
3. **一次性对话与可复用流程割裂**：好不容易调顺了「建用例 → 调商用 CAD 真值 → 对比指标 → 写报告 → 画白板」的节奏，换台 Mac 或开个新项目又得从头叮嘱 AI。

本项目将整套实战流程抽象并固化为一个**可一键复用的开源工程套件**：

- **SolidWorks 跨机桥接层（`solidworks_mcp/`，`:7879`）**：Mac 侧零第三方依赖（纯 Python 3 标准库 + HTTP/1.1 Keep-Alive + `sips` 兜底），经 Tailscale 直连 Windows 单线程 COM STA Worker，暴露 **18 个标准化 MCP 工具**（含 5 态诊断、`bisect_fillet_radius` 单 RPC 二分、`create_chamfer`、`get_tess_triangles` 无视锁屏轻量网格、队列过载 `503` 保护、`/shutdown` 优雅退出、文件自动 Base64 双向收发与动态加载 `swconst.tlb`）。
- **Siemens NX 跨机桥接层（`nx_mcp/`，`:7880`）**：采用**路线 B2 无头常驻 Worker**（`run_journal.exe` 单次签出许可、复用 NX 内置 Python 零额外依赖）+ **可选路线 B1 GUI 桥接** + **HTTP/1.1 Keep-Alive**，暴露 **16 个标准化 MCP 工具**，内置 5 态诊断契约（`OK`/`WARN_OK`/`REFUSED`/`SILENT_NOOP`）、`UndoMark` 单 RPC 内存二分半径探测、`FaceBlend(no_trim)` 未裁剪片体尸检、`create_chamfer`、`modify_feature`、无头三角网格直出，以及 SW + NX 双引擎保活看门狗。
- **明确工作模式（`docs/WORKFLOW_MODE.md`）**：把研发过程固化为 **5 阶段闭环（Frame → Oracle → Diff & Render → Iterate → Distill）**，每一步都有明确的输入、产出和门禁标准。
- **Obsidian 活文档体系（`obsidian-vault-starter/` + `docs/OBSIDIAN_OUTPUT_SPEC.md`）**：项目各自独立 Git 管理 `docs/`，通过**符号链接（Symlink）**零拷贝聚合进极简 Obsidian 主库（`Baseline` 主题 + `Dataview` 自动索引），每次迭代统一输出 **Design Spec + Benchmark 报告 + 视觉总览 + JSON Canvas 全景白板** 四件套。
- **统一几何建模 Skill 中心（`agent-kit/`）**：将几何调研报告离线 HTML 风格规范、5 阶段跨核闭环、**双商用核白盒探针（NX `PK_FACE_change` 3 通道探针 + SolidWorks 进程内 `ISwAddin` `PK_DEBUG` / `PartDoc` 事件 / 特征回滚快照 + 离线 Parasolid 轨迹解析工具链）**、Obsidian 四件套以及后续扩展的几何建模子能力统一收口为单一可扩展大 Skill（`cad-geometry-modeling`），通过 `init-mac-client.sh` / `install-skills.sh` 一次拉取、软链自动更新。

---

## 整体架构一览

```mermaid
flowchart LR
    subgraph Mac["Mac 编排大脑（任意网络）"]
        AI["AI 客户端 / Agent（Antigravity · Claude Code · Codex · Cursor · VS Code）"]
        Skill["agent-kit（AGENTS.md + SKILL.md 固化 5 阶段模式）"]
        SW_MCP["solidworks_mcp/server.py（零依赖 stdio + 绕代理 + sips）"]
        NX_MCP["nx_mcp/server.py（零依赖 stdio + Keep-Alive + 绕代理）"]
        LocalCAD["可选本地内核（FreeCAD OCCT / SolidCraft / 自研算法）"]
        Docs["项目仓库 docs/（设计书 · 报告 · 3D 图集 · .canvas 白板）"]
        Obsidian["Obsidian 极简主库（Projects/ 软链聚合 + Dataview）"]

        Skill -.->|"约束工作流与输出格式"| AI
        AI <-->|"MCP stdio"| SW_MCP
        AI <-->|"MCP stdio"| NX_MCP
        AI <-->|"本地脚本 / MCP"| LocalCAD
        AI -->|"阶段 5 自动沉淀"| Docs
        Docs -.->|"ln -s 零拷贝实时同步"| Obsidian
    end

    SW_MCP <==>|"Tailscale WireGuard（:7879）"| WinSW
    NX_MCP <==>|"Tailscale WireGuard（:7880）"| WinNX

    subgraph Win["Windows 算力与双商业真值节点（熄屏 / 锁屏可用）"]
        FW["Windows 防火墙（仅放行 100.64.0.0/10 -> 7879 & 7880）"]
        WinSW["sw_http_worker.py（Bearer Auth + 单线程 STA COM）"]
        SW["SolidWorks（Parasolid 商业内核）"]
        WinNX["nx_http_worker.py（Bearer Auth + 主线程队列 · B2 无头 / B1 GUI）"]
        NX["Siemens NX（Parasolid V39 商业内核）"]

        FW --> WinSW <-->|"pywin32 COM"| SW
        FW --> WinNX <-->|"NXOpen / UFSession"| NX
    end
```

---

## 核心工作模式：5 阶段闭环（F-O-D-I-K）

本套件推崇并固化了一套**面向硬核工程与几何算法的 5 阶段闭环工作模式**（详见 [docs/WORKFLOW_MODE.md](./docs/WORKFLOW_MODE.md)）：

| 阶段 | 代号 | 核心动作 | 关键产出 | 门禁标准 |
| --- | --- | --- | --- | --- |
| **1. 问题建模与正交假设** | **Frame** | 明确待验证问题、边界条件、正向用例 + 护栏拒算用例（Guardrails） | `cases.json` / 设计方案草案 | 假设之间可区分；失败用例有明确预期 |
| **2. 跨引擎真值取样** | **Oracle** | 通过 `solidworks` / `nx` MCP 驱动远程商业内核批量建模、二分扫参、导出 STEP 与指标 | `results_*.jsonl` / 真值 STEP | 原子执行、异常回滚或 `finally` 关文档、支持断点续跑 |
| **3. 量化对比与统一渲染** | **Diff & Render** | 对比体积/表面积/拓扑面边数/对称差；在 Mac 侧统一视角渲染 2D/3D 对比图 | 对比矩阵 + `assets/*.png` | 不依赖 Windows 锁屏截图，渲染视角一致 |
| **4. 本地代码迭代与回归** | **Iterate** | 迭代本地算法/代码，同步验证正向用例、护栏用例与全量回归套件 | 代码变更 + 回归日志 | 0 回归失败 + 护栏 100% 精准拒算 |
| **5. Obsidian 活文档固化** | **Distill** | 将原理、数据、图集与全景架构写入项目 `docs/`，实时同步至 Obsidian | 规格书 + 进度看板 + `.canvas` 白板 | 零散临时文件清零；Obsidian 中可一键复盘 |

---

## 仓库目录结构

```text
.
├── README.md                                  # 中文主入口
├── README_EN.md                               # 英文主入口
├── CHANGELOG.md                               # 版本更新说明（v0.4.0 / v0.3.0 / v0.2.0 / v0.1.0）
├── LICENSE                                    # MIT 协议
├── SECURITY.md                                # 安全模型、run_python 风险与 Token 轮换
├── docs/
│   ├── WORKFLOW_MODE.md                       # ⭐ 5 阶段闭环工作模式 SOP
│   ├── OBSIDIAN_OUTPUT_SPEC.md                # ⭐ Obsidian 软链聚合与四件套输出规范
│   ├── ARCHITECTURE_AND_SETUP.md              # Tailscale 双引擎跨机互联、代理/TUN 避坑与排障
│   └── MULTI_CLIENT_MCP.md                    # 7 大主流 AI 客户端 MCP 配置模板（SW + NX）
├── solidworks_mcp/                            # 脱敏版 SolidWorks 远程 MCP（Mac + Windows，18 工具）
│   ├── server.py                              # Mac 侧纯标准库 Keep-Alive MCP 桥接
│   ├── run.sh                                 # 自适应 Python 路径的启动脚本
│   ├── config.example.json                    # 配置模板
│   ├── test_mcp.py                            # 离线 Mock 18 工具协议自检
│   ├── windows_agent/                         # Windows 侧 HTTP/1.1 + COM STA Worker
│   └── pk_probe/                              # ⭐ 进程内白盒探针套件（PK_DEBUG + PartDoc 事件 + 回滚快照）
├── nx_mcp/                                    # 脱敏版 Siemens NX 远程 MCP（Mac + Windows，16 工具）
│   ├── server.py                              # Mac 侧纯标准库 Keep-Alive MCP 桥接
│   ├── run.sh                                 # 自适应 Python 路径的启动脚本
│   ├── config.example.json                    # 配置模板
│   ├── test_mcp.py                            # 离线 Fake NXOpen 全链路 16 工具自检
│   └── windows_agent/                         # Windows 侧 B2 无头 / B1 GUI Worker + 双引擎看门狗
├── obsidian-vault-starter/                    # ⭐ 极简 Obsidian 主库骨架与 4 套标准模板
│   ├── Welcome.md
│   ├── Projects/_索引.md                      # Dataview 自动聚合看板
│   ├── Projects/example-project/              # 含设计书、可视化报告、JSON Canvas 白板示范
│   └── Templates/                             # Design / Benchmark / Visual Progress / Daily 模板
├── agent-kit/                                 # ⭐ 统一几何建模 Skill 中心与项目规则包
│   ├── AGENTS.template.md                     # 放入项目根目录的 AGENTS.md 契约模板
│   └── skills/
│       ├── cad-geometry-modeling/             # ⭐ 统一几何建模超级 Skill（渐进式多模块扩展架构）
│       │   ├── SKILL.md                       # 总路由入口与全局铁律
│       │   ├── modules/                       # 01-HTML 报告 · 02-跨核闭环 · 03-NX 白盒探针 · 04-SW 白盒探针 · 扩展模板
│       │   ├── references/html-report/        # CSS 设计令牌 · 零依赖同步 3D Canvas · 1:1 2D SVG · 清单
│       │   └── scripts/                       # HTML 脚手架/门禁 · NX 白盒探针 · Parasolid 轨迹流式解析工具链
│       └── cad-obsidian-workflow/             # [兼容留存] 已并入 cad-geometry-modeling 模块 02
└── scripts/                                   # 一键初始化、Skill 挂载、三核验证与脚手架脚本
    ├── init-mac-client.sh                     # Mac 端一键配置 MCP + 统一大 Skill（支持 SW/NX/all/--skills-only）
    ├── install-skills.sh                      # 独立一键软链/复制挂载 cad-geometry-modeling 超级 Skill
    ├── tri-kernel-verify.py                   # SolidWorks + Siemens NX + 本地 OCCT 三核并发验证
    ├── link-project-to-vault.sh               # 一键软链项目 docs/ 到 Obsidian Vault
    └── scaffold-obsidian-report.py            # 一键生成新专题的文档 + Canvas 白板骨架
```

---

## 10 分钟快速上手

### 第 1 步：Windows 端启动 SolidWorks / Siemens NX Worker

1. 安装并登录 [Tailscale for Windows](https://tailscale.com/download/windows)。
2. **SolidWorks Worker（`:7879`）**：将 `solidworks_mcp/windows_agent/` 复制到 Windows（如 `C:\sw_mcp\windows_agent\`），用 **64 位 Python 3.10+** 安装依赖并放行防火墙：
   ```powershell
   cd C:\sw_mcp\windows_agent
   pip install -r requirements.txt
   New-NetFirewallRule -DisplayName "SolidWorks MCP Worker (Tailscale)" `
     -Direction Inbound -Protocol TCP -LocalPort 7879 -RemoteAddress 100.64.0.0/10 -Action Allow
   ```
   打开 SolidWorks（确保与终端权限一致），运行 `.\start_worker.ps1`。
3. **Siemens NX Worker（`:7880`，推荐 B2 无头常驻）**：将 `nx_mcp/windows_agent/` 复制到 Windows（如 `C:\nx_mcp\windows_agent\`），**无需安装额外第三方 Python 包**（复用 NX 内置 Python），放行防火墙后运行 `.\start_worker.ps1`：
   ```powershell
   New-NetFirewallRule -DisplayName "NX MCP Worker (Tailscale)" `
     -Direction Inbound -Protocol TCP -LocalPort 7880 -RemoteAddress 100.64.0.0/10 -Action Allow
   cd C:\nx_mcp\windows_agent
   .\start_worker.ps1
   ```
   - 两个 Worker 首次启动均会自动生成高熵随机 Token 写入本地 `worker_token.txt`（已 gitignore），并在终端打印 `Tailscale IPv4` 与 `token`。
   - 如需开机无管理员权限自动拉起并保活双引擎，可运行 `nx_mcp/windows_agent/install_autostart.ps1`；如需原生 NX 视口截图，可在 NX GUI 内按 `Alt+F8` 运行 `start_gui_bridge.py`（详见 [nx_mcp/README.md](./nx_mcp/README.md)）。

### 第 2 步：Mac 端克隆仓库、一键初始化与自检

1. 安装并登录 [Tailscale for macOS](https://tailscale.com/download/mac)（同账号直连，或通过 Tailscale Admin Console 的 **Share** 跨账号共享单台 Windows）。
2. 在新 Mac 上克隆仓库并执行一键初始化脚本（支持 `--target solidworks`、`--target nx` 或 `--target all`）：
   ```bash
   git clone https://github.com/liyongzheng666/cad-agent-lab.git
   cd cad-agent-lab

   # 仅初始化 SolidWorks（默认）
   ./scripts/init-mac-client.sh --ip <WIN_TAILSCALE_IP> --token <SW_TOKEN>

   # 仅初始化 Siemens NX
   ./scripts/init-mac-client.sh --target nx --ip <WIN_TAILSCALE_IP> --token <NX_TOKEN>

   # 一键同时初始化 SolidWorks + Siemens NX
   ./scripts/init-mac-client.sh --target all --ip <WIN_TAILSCALE_IP> --sw-token <SW_TOKEN> --nx-token <NX_TOKEN>
   ```
   脚本会自动修复脚本权限、生成本地 `config.json`（权限 `600`）、运行离线协议自检（`test_mcp.py`）、执行 `curl --noproxy '*'` 连通性探活、**自动软链挂载统一的 `cad-geometry-modeling` 超级 Skill**，并打印可直接粘贴到 Antigravity / Claude Code / Codex / VS Code 的绝对路径配置。如只需更新或单独安装 Skill，可运行 `./scripts/init-mac-client.sh --skills-only` 或 `./scripts/install-skills.sh --clean-legacy`。

### 第 3 步：建立极简 Obsidian 活知识库

1. 将 `obsidian-vault-starter/` 复制为你本地的 Obsidian Vault 目录（例如 `~/Obsidian/CAD-Lab-Vault`），在 Obsidian 中打开该目录。
2. 推荐安装两个极简社区插件与主题：
   - 主题：**Baseline**（可选，清爽卡片与表格排版）
   - 插件：**Dataview**（驱动 `Projects/_索引.md` 自动聚合）+ **Style Settings**（可选）
3. 用软链把你的任意研发项目文档挂载进 Obsidian（零拷贝、改代码库即实时同步）：
   ```bash
   ./scripts/link-project-to-vault.sh /path/to/your-project/docs ~/Obsidian/CAD-Lab-Vault your-project
   ```
4. 需要启动一个新研究/算法专题时，一键生成标准化四件套骨架（设计书 + 报告 + JSON Canvas 白板 + `assets/`）：
   ```bash
   python3 scripts/scaffold-obsidian-report.py \
     --project-docs /path/to/your-project/docs \
     --vault-project-name your-project \
     --slug cliff-fillet-v1 \
     --title "悬崖边扫描圆角 V1 方案"
   ```

### 第 4 步：把几何建模规范与工作模式固化到 AI Agent

参考 [agent-kit/README.md](./agent-kit/README.md)：
- 将 `agent-kit/AGENTS.template.md` 复制到你的项目根目录并重命名为 `AGENTS.md`（或 `CLAUDE.md`）；
- 运行 `./scripts/install-skills.sh --clean-legacy`（或已在第 2 步通过 `init-mac-client.sh` 自动完成），将统一的 `cad-geometry-modeling` 超级 Skill 软链至 `~/.agents/skills/` 与 `~/.gemini/config/skills/`。

从此以后，你在任意一台 Mac 上开启新对话，AI 都会自动按需加载 **离线 HTML 调研报告规范**、**5 阶段跨核闭环**以及后续持续沉淀进 `modules/` 的所有几何建模专题能力；跨机更新只需执行一次 `git pull`。

---

## 致谢与许可

- 本项目采用 [MIT License](./LICENSE) 开源。
- 使用前请务必阅读 [SECURITY.md](./SECURITY.md)，切勿将包含真实 Token 的 `config.json` 提交到公开仓库。
