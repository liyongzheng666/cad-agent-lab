# SolidWorks Remote MCP（Mac Keep-Alive 桥接 + Windows Tailscale STA COM Worker）

通过 Tailscale 加密内网，在 macOS 的任意 AI 客户端（Antigravity、Claude Code、Codex、VS Code、Cursor、Gemini CLI、OpenCode 等）中直接驱动远程 Windows 电脑上的 **SolidWorks**（已实测 SolidWorks 2026 / Parasolid），并与 `nx_mcp`（`:7880`）共享同一套 5 态诊断协议与 HTTP/1.1 Keep-Alive 传输层。

## 核心架构特性

- **Mac 侧零第三方依赖 + HTTP/1.1 Keep-Alive**：`server.py` 纯 Python 3 标准库实现 stdio MCP 桥接，复用长连接并自动断线重试，直连 Tailscale 内网绕过系统代理，支持 `config.json` 热读取与占位符防误用拦截，内置 `/usr/bin/sips` BMP→PNG 兜底转码。
- **Windows 单线程 STA COM 队列 + 过载保护**：所有 COM 调用投递至单线程 STA 队列串行执行，动态解析 `swconst.tlb` 枚举常量；支持 `MAX_QUEUE_DEPTH=4` 队列满载 `503` 保护、`GET /health` 忙闲观测、`POST /shutdown` 鉴权关停，以及 `%TEMP%\cad_mcp_stage\sw` 隔离暂存与自动过期清理。
- **与 NX 对齐的标准化 5 态诊断与单 RPC 二分**：`create_fillet` / `create_chamfer` 统一返回 `OK | WARN_OK | REFUSED | SILENT_NOOP`、`GetWhatsWrong()` 错误明细及几何/拓扑 `delta`，支持 `dry_run` / `rollback_on_fail`；`bisect_fillet_radius` 在单次 RPC 内自动二分临界失效半径 $R_{\max}$；`get_tess_triangles` 直接提取轻量三角网格，彻底免疫 Windows 锁屏黑图。
- **默认仅绑定 Tailscale IPv4**：`start_worker.ps1` 自动绑定至 `tailscale ip -4`（未检测到 Tailscale 时退回 `127.0.0.1`，可用 `SW_WORKER_HOST` 覆盖），避免局域网暴露。

## 目录结构

- `server.py` / `run.sh`：Mac 侧 stdio MCP 桥接服务（纯标准库 + Keep-Alive + 绕代理 + `sips` 转码 + 最小 `PATH` 下自适应探测 `python3`）
- `config.example.json`：配置模板（复制为 `config.json` 填入目标 IP 与 Token；`config.json` 已 gitignore 且每次调用热读取）
- `test_mcp.py`：Mac 侧本地 Mock 端到端测试（离线验证 18 工具协议、Keep-Alive、`sips`、401 鉴权及占位符拦截）
- `windows_agent/sw_http_worker.py`：Windows 侧 HTTP/1.1 + 单线程 STA COM Worker（启动自动解析 `swconst.tlb`）
- `windows_agent/start_worker.ps1` / `start_worker.bat`：Windows 启动脚本（首次运行自动生成高熵随机 Token 写入本地 `worker_token.txt`，默认仅绑定 Tailscale IPv4）
- `windows_agent/requirements.txt`：Windows 唯一依赖（`pywin32>=306`）
- `pk_probe/`：**进程内白盒探针套件**（C# `ISwAddin` `PkProbeAddin4.cs` `PK_DEBUG` 录播 + `PkProbeAddin6.cs` 22 项 `PartDoc` 事件探针 + `sw_rollback_snapshot.py` 特征回滚 `.x_b`/`.x_t` 快照 + 一键编译注册/卸载脚本，详见 [pk_probe/README.md](./pk_probe/README.md)）

## 快速部署（3 步）

### 第 1 步：Windows 端启动 Worker

将 `windows_agent/` 复制到 Windows 电脑（例如 `C:\sw_mcp\windows_agent\`）：

```powershell
cd C:\sw_mcp\windows_agent
pip install -r requirements.txt
```

以**管理员 PowerShell**放行防火墙（仅允许 Tailscale 网段 `100.64.0.0/10` 访问 TCP `7879`）：

```powershell
New-NetFirewallRule -DisplayName "SolidWorks MCP Worker (Tailscale)" `
  -Direction Inbound -Protocol TCP -LocalPort 7879 -RemoteAddress 100.64.0.0/10 -Action Allow
```

打开 SolidWorks（确保与终端权限一致：同为普通权限或同为管理员），然后运行：

```powershell
.\start_worker.ps1
```

首次运行会自动生成随机 Token 保存到 `worker_token.txt`（已加入 `.gitignore`），并在终端打印 `Tailscale IPv4` 和 `token`。如需开机自动保活 SolidWorks + Siemens NX 双引擎，可运行 `nx_mcp/windows_agent/install_autostart.ps1`。

### 第 2 步：Mac 端初始化配置

推荐使用仓库根目录一键脚本：

```bash
./scripts/init-mac-client.sh --target solidworks --ip <WIN_TAILSCALE_IP> --token <TOKEN_FROM_WINDOWS>
```

或手工配置：

```bash
chmod +x run.sh test_mcp.py
cp config.example.json config.json
```

编辑 `config.json`，填入第 1 步输出的 Windows Tailscale IP 和 Token：

```json
{
  "base_url": "http://100.x.y.z:7879",
  "token": "<YOUR_32_HEX_TOKEN>",
  "timeout_s": 60
}
```

### 第 3 步：验证连通性与本地协议

```bash
# 1. 验证 Mac 本地 stdio MCP 与 sips（离线 Mock，18 工具）
python3 test_mcp.py

# 2. 验证 Tailscale 网络与 Windows Worker（务必加 --noproxy '*'）
curl --noproxy '*' -sS http://100.x.y.z:7879/health
```

> 完整的双引擎架构细节、代理软件 TUN 避坑、跨账号共享及全客户端注册指南见上层目录：[docs/ARCHITECTURE_AND_SETUP.md](../docs/ARCHITECTURE_AND_SETUP.md) 与 [docs/MULTI_CLIENT_MCP.md](../docs/MULTI_CLIENT_MCP.md)。

## 暴露的 18 个 MCP 工具

所有线性尺寸/坐标统一使用 **mm**，角度使用 **deg**（Worker 自动与 SolidWorks COM 的米/弧度互转），全部工具均支持可选 `timeout_s`（1~300s）：

- **会话与文件（6 个）**：`version`、`list_documents`、`open_file`（支持 `local_path` 自动 Base64 上传或 `remote_path`，自动清理过期暂存）、`close_document`、`export_file`（`step` / `x_t` / `sldprt` / `stl` 自动回传至 Mac）、`screenshot`（自动切标准视角，Windows 优先 Pillow 转 PNG，Mac `sips` 兜底）
- **特征、尺寸与配置（5 个）**：`list_features`、`list_dimensions`（递归扫描被吸收的子草图，返回 `is_driving` / `parent_feature`）、`set_dimension`（支持 `config_scope`: `this` / `all` 与写状态校验）、`configurations`（`list` / `switch` / `create` / `delete`）、`rebuild`（含 `GetWhatsWrong()` 错误清单）
- **拓扑、网格与圆角/倒角诊断（6 个）**：
  - `inspect_body`（体积/表面积/质心/包围盒/边坐标指纹）
  - `get_tess_triangles`（直接经 `IFace2.GetTessTriangles` 提取轻量三角网格，免疫 Windows 锁屏黑图）
  - `create_fillet`（支持按点坐标或 1-based 边索引选边、`overflow_type`、`dry_run`/`rollback_on_fail`，返回 5 态诊断与 `delta`）
  - `bisect_fillet_radius`（单次 RPC 内自动二分临界半径 $R_{\max}$ 并自动回滚每次探测）
  - `create_chamfer`（支持 `symmetric` / `two_offsets` / `offset_and_angle`、`flip_direction`、`keep_features`、`tangent_propagation`、`dry_run`/`rollback_on_fail` 与 5 态诊断）
  - `modify_fillet`（改半径 / 改溢出模式 / 抑制 / 删除）
- **高级脚本（1 个）**：`run_python`（Windows STA 线程内直接执行 Python，注入 `sw` / `doc` / `swconst` / `helpers`）
