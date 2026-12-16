# Security Policy / 安全策略

## Security Model（纵深防御模型）

本项目通过三层机制保护跨机 CAD 远程调用链路（SolidWorks `:7879` 与 Siemens NX `:7880`）：

1. **网络层加密与隔离**：所有通信走 Tailscale WireGuard 点对点加密隧道，不暴露公网端口；`solidworks_mcp` 与 `nx_mcp` 的 Windows 启动脚本均默认仅监听本机 Tailscale IPv4（未检测到 Tailscale 时回退至 `127.0.0.1`），进一步避免局域网暴露。
2. **主机防火墙最小授权**：Windows 防火墙入站规则仅放行 Tailscale CGNAT 网段 `100.64.0.0/10` 访问 `TCP 7879`（SolidWorks）与 `TCP 7880`（Siemens NX），拒绝公网与同局域网其他主机访问。
3. **应用层鉴权**：两个 Worker 的 `/rpc` 与 `/shutdown` 接口均强制校验 `Authorization: Bearer <token>`，使用 `hmac.compare_digest` 恒定时间比对防时序攻击。

## High-Risk Capability Notice（`run_python` 风险提示）

> [!CAUTION]
> `solidworks_mcp` 与 `nx_mcp` 内置的 `run_python` 工具允许在 Windows Worker 进程上下文中执行任意 Python 代码（用于复杂 SolidWorks COM / NXOpen API 自动化）。这意味着 **Bearer Token 等同于该 Windows 主机的远程脚本执行凭据**。

请严格遵守以下安全实践：

1. **绝不提交真实配置**：`solidworks_mcp/config.json`、`solidworks_mcp/windows_agent/worker_token.txt`、`nx_mcp/config.json` 与 `nx_mcp/windows_agent/worker_token.txt` 均已在 `.gitignore` 中忽略，请勿使用 `git add -f` 强制提交。
2. **必须使用高熵随机 Token**：使用以下任一命令生成至少 128-bit（32 位十六进制）的随机 Token（推荐为 SolidWorks 与 NX 分别使用独立 Token）：
   ```bash
   # macOS / Linux
   python3 -c 'import secrets; print(secrets.token_hex(16))'
   ```
   ```powershell
   # Windows PowerShell
   python -c "import secrets; print(secrets.token_hex(16))"
   ```
3. **跨人员协作使用 Tailscale Node Sharing**：给他人 Mac 接入时，请通过 Tailscale Admin Console 仅 **Share** Windows 单台节点，切勿共享你的 Tailscale 主账号。
4. **及时撤销与轮换**：当某台外部 Mac 不再需要访问时：
   - 在 Tailscale 管理后台取消该节点的共享或移除设备；
   - 生成新 Token，更新 Windows 对应 `worker_token.txt`（或 `SW_WORKER_TOKEN` / `NX_WORKER_TOKEN`）并重启 Worker；
   - 同步更新受信任 Mac 的 `config.json`。
5. **生产/高敏环境裁剪**：如只需受控的标准建模工具而不需要任意脚本执行，可在 `solidworks_mcp/windows_agent/sw_http_worker.py` 与 `nx_mcp/windows_agent/nx_http_worker.py` 中注释或禁用 `action == "run_python"` 分支。
