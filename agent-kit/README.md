# Agent Kit — 统一几何建模 Skill 中心与项目规则包

本目录把 **「几何建模调研 HTML 规范 + SolidWorks / Siemens NX 跨机验证 + 5 阶段闭环 + Obsidian 四件套输出」** 统一收口为一个可扩展的超级 Skill（**`cad-geometry-modeling`**），避免几何建模相关能力拆成十几个零散 Skill，同时与 `cad-agent-lab` 的 MCP 仓库合二为一，**一次克隆 / 拉取即完成 MCP 与全部几何 Skill 的配置与更新**。

---

## 目录结构

```text
agent-kit/
├── AGENTS.template.md                             # 放入研发项目根目录的 AGENTS.md 契约模板
├── README.md                                      # 本说明文档
└── skills/
    ├── cad-geometry-modeling/                     # ⭐ 统一几何建模超级 Skill（唯一主入口）
    │   ├── SKILL.md                               # 总路由表 + 全局铁律 + 扩展指南（渐进式披露）
    │   ├── modules/
    │   │   ├── 01-html-research-report.md         # 模块 01：三仓沉淀的几何调研报告 HTML 风格与可视化规范
    │   │   ├── 02-cross-kernel-obsidian-workflow.md # 模块 02：5 阶段跨核闭环 + SW/NX MCP + Obsidian 四件套
    │   │   ├── 03-nx-pk-debug-whitebox-probe.md   # 模块 03：Siemens NX 3 通道 PK_DEBUG 白盒探针与追踪
    │   │   ├── 04-sw-pk-debug-whitebox-probe.md   # 模块 04：SolidWorks 进程内白盒探针（PK_DEBUG + 事件 + 快照）
    │   │   └── _MODULE_TEMPLATE.md                # 新增子模块的标准模板
    │   ├── references/
    │   │   └── html-report/                       # 可复用设计令牌 CSS / 同步 3D Canvas / 1:1 2D SVG / 自检清单
    │   └── scripts/
    │       ├── scaffold_html_report.py            # 一键生成 5 种原型离线 HTML 骨架
    │       ├── check_html_report.py               # 交付前脱敏 / 零 CDN / 结构门禁检查
    │       ├── nx_pk_face_change_probe.py         # NX 3 通道 PK_FACE_change 白盒探针
    │       ├── pk_trace_parser.py                 # 零依赖流式 PK_DEBUG XML 解析器
    │       ├── pk_trace_parts.py                  # 零依赖提取内嵌 plm:XTData 快照
    │       ├── pk_model_dump.py                   # XT node_id 边面几何导出器
    │       ├── pk_chain.py                        # 带几何标注的 PK 调用链生成器
    │       └── pk_fix_blends_io.py                # PK_BODY_fix_blends 进出模差异与 SVG 线框生成器
    └── cad-obsidian-workflow/                     # [兼容留存] 原单功能 Skill，核心内容已并入模块 02
```

---

## 一键安装与持续同步流程

### 1. 与 MCP 一体化初始化（新 Mac 推荐）

直接运行根目录的一键初始化脚本，会自动完成 SolidWorks / NX MCP 初始化**并**自动挂载 `cad-geometry-modeling` Skill（默认软链模式）：

```bash
./scripts/init-mac-client.sh --target all --ip <WIN_TAILSCALE_IP> --sw-token <SW_TOKEN> --nx-token <NX_TOKEN>
```

### 2. 单独安装 / 切换为统一大 Skill

如果只需要安装或同步 Skill（例如纯本地开发机、或从旧版 `cad-obsidian-workflow` 平滑迁移）：

```bash
# 默认软链到 ~/.agents/skills 与 ~/.gemini/config/skills，并清理旧版独立软链
./scripts/install-skills.sh --clean-legacy

# 或通过主脚本入口仅安装 Skill
./scripts/init-mac-client.sh --skills-only --clean-legacy-skills

# 若需部署到离线/无源码同步环境，可改为复制模式
./scripts/install-skills.sh --mode copy
```

> **零成本升级**：默认使用软链（`symlink`）挂载后，日后本仓库新增任何几何建模子模块，其他机器只需执行 `git pull` 即可自动生效，无需重新复制文件。

### 3. 项目级规则固化（可选）

将 [AGENTS.template.md](./AGENTS.template.md) 复制到你的研发项目根目录：

```bash
cp agent-kit/AGENTS.template.md /path/to/your-project/AGENTS.md
```

- **Antigravity / Codex / OpenCode**：自动读取项目根目录 `AGENTS.md`。
- **Claude Code**：可建立软链 `ln -s AGENTS.md CLAUDE.md`。
- **Cursor**：可复制为 `.cursor/rules/cad-geometry-modeling.mdc`。

---

## 如何持续沉淀新的几何建模子 Skill

后续新增几何建模方法论（如跨内核拓扑选择器协议、圆角/倒角/阵列/抽壳/布尔专题排障、统一 3D 渲染出图、测试集自动化入库）时，统一维护在 `skills/cad-geometry-modeling/` 内：

1. 复制 `modules/_MODULE_TEMPLATE.md` 为 `modules/<NN>-<topic-slug>.md`；
2. 如有可复用样式/代码/数据规范放入 `references/<topic-slug>/`，可执行校验或脚手架放入 `scripts/`；
3. 在 `SKILL.md` 的模块路由表与顶部 `description` 中登记触发关键词；
4. 运行 `./scripts/install-skills.sh --verify-only` 自检并提交推送。
