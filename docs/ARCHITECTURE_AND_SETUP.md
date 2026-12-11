# Tailscale + SolidWorks MCP 跨机互联架构与运维指南

本文档详解 **Mac 编排端 ↔ Tailscale 加密内网 ↔ Windows SolidWorks COM Worker** 的完整技术实现、部署方式、代理共存避坑及故障排查。

---

## 1. 架构设计与核心原则

```mermaid
flowchart LR
    subgraph Mac["macOS 客户端（任意网络）"]
        AI["AI 客户端（Antigravity / Claude Code / Codex / VS Code）"]
        Bridge["solidworks_mcp/server.py（纯标准库 stdio MCP）"]
        Cfg["config.json（热读取）"]
        Sips["/usr/bin/sips（BMP -> PNG）"]
        TS_Mac["Tailscale macOS（100.64.0.0/10）"]

        AI <-->|"JSON-RPC 2.0"| Bridge
        Cfg -.-> Bridge
        Bridge <--> Sips
        Bridge <-->|"HTTP POST /rpc（Bearer Token, 绕代理）"| TS_Mac
    end

    TS_Mac <==>|"WireGuard 加密隧道"| TS_Win

    subgraph Win["Windows 算力主机"]
        TS_Win["Tailscale Windows（100.x.y.z）"]
        FW["Windows 防火墙（仅放行 100.64.0.0/10 -> 7879）"]
        HTTP["ThreadingHTTPServer（0.0.0.0:7879）"]
        STA["SolidWorksStaWorker（单线程 STA 队列 + swconst.tlb）"]
        SW["SolidWorks（交互式桌面会话）"]

        TS_Win --> FW --> HTTP <--> STA <-->|"pywin32 COM"| SW
    end
```

### 关键工程决策

1. **Mac 侧零第三方依赖**：`server.py` 全部使用 Python 3 标准库实现 MCP stdio 服务端，截图转码直接调用 macOS 内置 `/usr/bin/sips`，无需在每台 Mac 折腾 Python 虚拟环境。
2. **热读取配置 + 环境变量覆写**：每次 MCP 工具调用实时读取同目录 `config.json`（优先读取环境变量 `SW_MCP_URL` / `SW_MCP_TOKEN` / `SW_MCP_TIMEOUT_S`），更换 IP、Token 或超时无需重启 AI 客户端。
3. **显式绕过本机 HTTP 代理**：`server.py` 使用 `urllib.request.build_opener(urllib.request.ProxyHandler({}))`，防止 Clash / Surge 等系统 HTTP 代理把 Tailscale `100.x.y.z` 内网流量劫持到代理端口。
4. **Windows 单线程 STA COM 队列**：HTTP 服务可并发接入，但所有 SolidWorks COM 调用全部投递到单个初始化了 `pythoncom.CoInitialize()` 的 STA 线程串行执行，彻底避免 COM 跨线程崩溃。
5. **动态解析 `swconst.tlb`**：Worker 启动挂接 SolidWorks 后自动定位安装目录的 `swconst.tlb` 并通过 `pythoncom.LoadTypeLib` 提取全部枚举常量，兼容不同年份与 SP 版本的 SolidWorks。
6. **跨机文件透明 Base64 传输**：无需配置 SMB 共享目录；`open_file(local_path=...)` 自动上传至 Windows `%TEMP%\sw_mcp_stage\`，`export_file` / `screenshot` 自动回传至 Mac 指定路径。

---

## 2. Windows 算力端部署与长期运维

### 2.1 部署步骤

1. 在 Windows 安装并登录 [Tailscale](https://tailscale.com/download/windows)。
2. 拷贝 `solidworks_mcp/windows_agent/` 至固定目录（例如 `C:\sw_mcp\windows_agent\`）。
3. 确认已安装 **64 位 Python 3.10+**，安装唯一依赖：
   ```powershell
   cd C:\sw_mcp\windows_agent
   pip install -r requirements.txt   # pywin32>=306
   ```
4. 以**管理员身份**打开 PowerShell，放行仅限 Tailscale 网段（`100.64.0.0/10`）访问 TCP `7879`：
   ```powershell
   New-NetFirewallRule -DisplayName "SolidWorks MCP Worker (Tailscale)" `
     -Direction Inbound -Protocol TCP -LocalPort 7879 `
     -RemoteAddress 100.64.0.0/10 -Action Allow
   ```
5. 打开 SolidWorks，运行 `.\start_worker.ps1`（或双击 `start_worker.bat`）。
   - 首次运行会自动生成 32 位十六进制随机 Token 保存到同目录 `worker_token.txt`（已 gitignore），并在终端输出你的 `Tailscale IPv4` 与 `token`。
   - **开机自启**：按 `Win + R` 输入 `shell:startup`，将 `start_worker.bat` 快捷方式拖入即可。

> [!CAUTION]
> **Windows 权限一致性（UIPI 隔离）**：运行 `start_worker.ps1` 的终端必须与 SolidWorks 进程处于**相同的权限级别**（同为普通用户权限，或同为管理员权限），否则 `GetActiveObject("SldWorks.Application")` 会被系统拦截失败。

### 2.2 Windows 熄屏 / 锁屏 / 休眠行为对照

| Windows 状态 | 改尺寸 / 建圆角 / 拓扑检测 / 导出 STEP | `screenshot` 视口截图 |
| --- | --- | --- |
| **正常亮屏 / 仅显示器熄屏**（未锁屏、未睡眠） | 完全正常 | 通常正常 |
| **锁屏状态（`Win+L`）** | **正常**（COM 与 Parasolid 几何内核照常运行） | **可能截出黑图/白图**（安全桌面挂起 OpenGL 渲染） |
| **睡眠 / 休眠 / 重启后未登录桌面** | **不可用**（网络中断或无交互式桌面会话） | **不可用** |

**无人值守建议**：
- 在 Windows 电源选项中可保持显示器自动熄屏，但将**「使计算机进入睡眠状态」设为「从不」**。
- 确保 SolidWorks 启动后无未关闭的模态弹窗（弹窗会阻塞 COM 直到超时）。
- 推荐以 **`export_file(format="step")` 拉回 Mac 本地渲染** 为主要可视化方案，彻底免疫 Windows 锁屏黑图。

---

## 3. 多台 Mac 接入方式（个人多机 vs 团队跨账号共享）

### 方案 A：自己的多台 Mac（登录同一 Tailscale 账号）
- 在新 Mac 安装 Tailscale 并登录同一个账号。
- 执行 `tailscale status` 看到 Windows 主机的 `100.x.y.z` 在线即可，Windows 防火墙天然放行整个 `100.64.0.0/10`，**Windows 端零改动**。

### 方案 B：同事/协作方的 Mac（不同 Tailscale 账号，安全单机共享）
- **不要共享你的 Tailscale 主账号密码！**
- 管理员登录 Tailscale Admin Console（`https://login.tailscale.com/admin/machines`）→ 找到 Windows 节点 → 点右侧 `...` → **Share...** → 邀请对方 Tailscale 账号。
- 对方接受后仅能访问这一台 Windows 节点（看不到你 Tailnet 内的其他设备）。
- **注意**：跨账号共享时，对方 Mac 执行 `tailscale status` 看到的 Windows 节点 IP **可能与原 Tailnet 中的 IP 不同**（但仍属于 `100.64.0.0/10`），新 Mac 的 `config.json` 必须填写对方 `tailscale status` 实际看到的 IP。

### 多 Mac 共享同一台 Windows 的并发注意
- Windows Worker 为单实例单线程 STA 串行队列，所有 Mac 共享同一个 SolidWorks 窗口与 `ActiveDoc`。
- 多人/多机使用时建议**错峰操作**，并在自动化脚本的 `finally` 中始终 `close_document(save=False)`；跨机上传测试文件时加各自前缀避免 `%TEMP%\sw_mcp_stage\` 同名覆盖。

---

## 4. Mac 代理软件与 Tailscale 共存避坑（高频踩坑！）

macOS 上运行 Clash Verge / Mihomo / Surge 等代理软件时，系统代理默认忽略列表（`ExceptionsList`）通常只包含 `127.0.0.1`、`10.0.0.0/8`、`172.16.0.0/12`、`192.168.0.0/16`，**不包含 Tailscale 的 `100.64.0.0/10`**！

1. **普通系统代理（HTTP/SOCKS）模式**：
   - `server.py` 已内置 `ProxyHandler({})`，MCP 调用**自动不受影响**。
   - 手动终端测试 `curl` 务必加 `--noproxy '*'`：
     ```bash
     curl --noproxy '*' -sS http://<WIN_TAILSCALE_IP>:7879/health
     ```
   - 独立 Python 脚本直连 `/rpc` 时，同样需要 `ProxyHandler({})`（`urllib`）或 `proxies={"http": None, "https": None}`（`requests`）。
2. **TUN / 增强模式（虚拟网卡）**：
   - 若开启 TUN 后 `curl --noproxy '*'` 仍超时，通常是 TUN 抢占了 `100.64.0.0/10` 路由或拦截了 `*.ts.net` DNS。
   - **Clash Verge / Mihomo** 请在覆写配置中加入：
     ```yaml
     tun:
       route-exclude-address:
         - 100.64.0.0/10
     dns:
       fake-ip-filter:
         - "*.ts.net"
     ```
   - **Surge** 请在 `[General]` 中确保 `skip-proxy` 与 `tun-excluded-routes` 包含 `100.64.0.0/10`（及 `*.ts.net`）。

---

## 5. 底层 HTTP RPC 协议与 `run_python` COM 避坑

### 5.1 底层 HTTP 接口（供批量 Benchmark 脚本直连）

- `GET http://<WIN_TS_IP>:7879/health`：免鉴权健康探活，返回 `{"ok": true, "service": "solidworks-com-worker", "host": "..."}`。
- `POST http://<WIN_TS_IP>:7879/rpc`：
  - Header：`Content-Type: application/json`、`Authorization: Bearer <TOKEN>`
  - Body：`{"action": "<tool_name>", "params": { ... }, "timeout_s": 60}`

### 5.2 `run_python` 远程编写 SolidWorks COM 脚本的 4 条铁律

1. **无参方法一律走 `helpers["get0"]`**：`pywin32` 晚绑定（`CDispatch`）会把部分无参方法直接求值为标量，调用 `obj.GetTitle()` 可能报 `'str'/'bool'/'float' object is not callable`；必须写成 `helpers["get0"](obj, "GetTitle")`。
2. **`ByRef` 输出参数走 `helpers["byref_i4"]`**：如 `OpenDoc6` / `SaveAs3` 的 `Errors`/`Warnings` 参数必须传 `err = helpers["byref_i4"](0)` 并用 `helpers["byref_val"](err)` 读取，否则报 `(-2147352571, '类型不匹配。')`。
3. **兼容非英文版 SolidWorks 基准面名**：中文版 SolidWorks 默认基准面为 `前视基准面` / `上视基准面` / `右视基准面`；选基准面时建议优先按 `RefPlane` 顺序（1=前视、2=上视、3=右视）兜底，勿硬编码 `Front Plane`。
4. **原生 COM 单位为米和弧度**：虽然 15 个内置 MCP 工具已统一换算为 `mm`/`deg`，但在 `run_python` 内直接操作 `sw`/`doc` 对象时需使用 `helpers["mm_to_m"]`（`1e-3`）与 `helpers["m_to_mm"]`（`1000.0`）。

---

## 6. 故障排查速查表

| 现象 / 报错 | 常见根因 | 解决方法 |
| --- | --- | --- |
| `Failed to reach ... timed out` | Windows 睡眠/未启动 Worker；Tailscale 掉线；Mac 代理 TUN 抢占 `100.64.0.0/10`；防火墙拦截 | 先跑 `tailscale status` 与 `tailscale ping <IP>`；关 TUN 后测 `curl --noproxy '*' http://<IP>:7879/health`；检查 Win 桌面与防火墙 |
| `tailscale ping` 通但 `curl` 不通 | 未加 `--noproxy '*'`；Windows 防火墙未放行 `7879`；Worker 未运行 | 加 `--noproxy '*'` 重试；在 Win 本地测 `curl http://127.0.0.1:7879/health` |
| `http_status: 401`, `Unauthorized` | Mac `config.json` 与 Win `worker_token.txt` / `SW_WORKER_TOKEN` 不一致 | 检查两边 Token 是否完全一致（无多余空格/换行） |
| AI 客户端报 MCP 启动失败 | `run.sh` 无执行权限；macOS quarantine 拦截；配置写了 `~` 而非绝对路径 | 运行 `./scripts/init-mac-client.sh` 或手工 `chmod +x` + `xattr -dr com.apple.quarantine`，并核实配置中使用绝对路径 |
| `SolidWorks STA operation '...' timed out` | Windows 端 SW 出现模态弹窗，或复杂几何重建超 60s | 检查并关闭 Windows 弹窗；复杂操作显式传 `timeout_s: 180` |
| `screenshot` 返回黑图/白图 | Windows 处于锁屏状态，OpenGL 上下文挂起 | 解锁 Windows，或改用 `export_file(format="step")` 拉回 Mac 本地渲染 |
