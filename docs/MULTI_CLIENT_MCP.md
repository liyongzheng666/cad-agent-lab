# 全主流 AI 客户端 MCP 注册配置大全

在 Mac 上运行完 `./scripts/init-mac-client.sh` 之后，将下面对应客户端配置中的 `/ABSOLUTE/PATH/TO/solidworks_mcp/run.sh` 替换为你的**真实绝对路径**（可用 `realpath solidworks_mcp/run.sh` 查看，**JSON 中不要写 `~`**）。

> [!TIP]
> 本项目的 `solidworks_mcp/run.sh` 已内置 `python3` 路径自动探测（优先 `SW_MCP_PYTHON`，其次 `PATH`、`/opt/homebrew/bin/python3`、`/usr/local/bin/python3`、`/usr/bin/python3`），即使在 macOS GUI 客户端的极简环境变量下也能稳定启动。

---

## 1. Antigravity

配置文件：`~/.gemini/config/mcp_config.json`（保留你已有的其他 `mcpServers`，追加 `"solidworks"`）：

```json
{
  "mcpServers": {
    "solidworks": {
      "command": "/ABSOLUTE/PATH/TO/solidworks_mcp/run.sh",
      "args": []
    }
  }
}
```

## 2. Claude Code

命令行一键添加：

```bash
claude mcp add solidworks -- /ABSOLUTE/PATH/TO/solidworks_mcp/run.sh
```

或手动编辑 `~/.claude.json`：

```json
{
  "mcpServers": {
    "solidworks": {
      "type": "stdio",
      "command": "/ABSOLUTE/PATH/TO/solidworks_mcp/run.sh",
      "args": []
    }
  }
}
```

## 3. Codex CLI / Codex App

配置文件：`~/.codex/config.toml`：

```toml
[mcp_servers.solidworks]
command = "/ABSOLUTE/PATH/TO/solidworks_mcp/run.sh"
args = []
```

## 4. VS Code / GitHub Copilot

配置文件：`~/Library/Application Support/Code/User/mcp.json`（注意顶层字段为 `"servers"`）：

```json
{
  "servers": {
    "solidworks": {
      "type": "stdio",
      "command": "/ABSOLUTE/PATH/TO/solidworks_mcp/run.sh",
      "args": []
    }
  }
}
```

## 5. Gemini CLI

配置文件：`~/.gemini/settings.json`：

```json
{
  "mcpServers": {
    "solidworks": {
      "command": "/ABSOLUTE/PATH/TO/solidworks_mcp/run.sh",
      "args": []
    }
  }
}
```

## 6. OpenCode

配置文件：`~/.config/opencode/opencode.json`：

```json
{
  "mcp": {
    "solidworks": {
      "type": "local",
      "enabled": true,
      "command": [
        "/ABSOLUTE/PATH/TO/solidworks_mcp/run.sh"
      ]
    }
  }
}
```

## 7. Cursor / Claude Desktop

- **Cursor**：`~/.cursor/mcp.json`
- **Claude Desktop**：`~/Library/Application Support/Claude/claude_desktop_config.json`

格式均与 Antigravity 相同：

```json
{
  "mcpServers": {
    "solidworks": {
      "command": "/ABSOLUTE/PATH/TO/solidworks_mcp/run.sh",
      "args": []
    }
  }
}
```

---

## 注册后验收

重启或重载客户端 MCP 后，在对话框直接发送：

> 请调用 `solidworks` MCP 的 `version` 和 `list_documents` 工具，确认远程 SolidWorks 连通正常。

正常应返回 `revision`、`executable`、`open_document_count`、`swconst_count` 等字段。

---

## 附：发给新 Mac 上 AI 助手的一键接入提示词

将本开源仓库克隆到新 Mac 后，直接打开你的 AI 客户端并发送以下提示词即可自动完成配置：

```text
请帮我按本仓库的文档在这台 Mac 上完成 SolidWorks 远程 MCP 与 Obsidian 工作流初始化：
1. 检查 python3、sips 和 tailscale 状态，确认能看到远程 Windows 节点的 Tailscale IPv4。
2. 引导我运行 ./scripts/init-mac-client.sh --ip <WIN_TS_IP> --token <TOKEN>（若尚未拿到 IP/Token 先提醒我从 Windows 的 start_worker.ps1 输出获取）。
3. 确认 test_mcp.py 离线自检与 curl --noproxy '*' /health 探活全部通过。
4. 将 solidworks_mcp/run.sh 以绝对路径注册到本机 AI 客户端的 MCP 配置文件（保留原有其他 MCP 配置不覆盖）。
5. 询问我的 Obsidian Vault 路径，帮我用 ./scripts/link-project-to-vault.sh 挂接项目文档，并安装 agent-kit/skills/cad-obsidian-workflow Skill。
```
