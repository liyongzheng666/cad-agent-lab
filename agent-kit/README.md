# Agent Kit — 将工作模式固化到 AI 助手

本目录用于把 **「Tailscale + SolidWorks / Siemens NX MCP 跨机验证 + 5 阶段闭环 + Obsidian 四件套输出」** 固化为 AI Agent 的长期默认行为，避免每次新开对话或换一台 Mac 都要重复交代规范。

## 安装方式

### 1. 项目级规则固化（推荐：所有主流 AI 工具通用）

将 [AGENTS.template.md](./AGENTS.template.md) 复制到你的研发项目根目录：

```bash
cp agent-kit/AGENTS.template.md /path/to/your-project/AGENTS.md
```

- **Antigravity / Codex / OpenCode**：自动读取项目根目录的 `AGENTS.md`。
- **Claude Code**：可复制或软链为 `CLAUDE.md`（`ln -s AGENTS.md CLAUDE.md`）。
- **Cursor**：可复制为 `.cursor/rules/cad-obsidian-workflow.mdc`。

复制后请按你的项目实际情况填写顶部的「项目基本信息（Project Context）」占位符（如项目名称、本地内核命令、Obsidian Vault 挂载名）。

### 2. 全局 Skill 安装（Antigravity / 通用 Agent Skills）

将 `skills/cad-obsidian-workflow/` 复制或软链到你的全局 Skills 目录：

```bash
# Antigravity
mkdir -p ~/.gemini/config/skills
cp -R agent-kit/skills/cad-obsidian-workflow ~/.gemini/config/skills/

# 通用 .agents 生态（Codex / Claude Code / 多工具兼容）
mkdir -p ~/.agents/skills
cp -R agent-kit/skills/cad-obsidian-workflow ~/.agents/skills/
```

安装后，当你在任意项目中提到「用 SolidWorks 对比验证」「沉淀到 Obsidian」「生成架构白板 / 实验报告」或进入新里程碑时，AI 将自动加载该 Skill 并按规范执行。
