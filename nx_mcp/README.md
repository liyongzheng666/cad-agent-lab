# Siemens NX Remote MCP（路线 B2 无头常驻 Worker + Mac Keep-Alive 桥接）

通过 Tailscale 加密内网，在 macOS 的任意 AI 客户端（Antigravity、Claude Code、Codex、VS Code、Cursor、Gemini CLI、OpenCode 等）中直接驱动远程 Windows 工作站上的 **Siemens NX**（已实测 NX 2606 / Parasolid V39），可与 `solidworks_mcp`（`:7879`）并发运行构成双商业内核真值验证节点。

## 核心架构特性

- **路线 B2 无头常驻守护（推荐）**：由 `%UGII_BASE_DIR%\NXBIN\run_journal.exe` 一次性拉起常驻进程，仅签出一次许可，无 GUI 窗口弹窗与跨进程 COM 损耗；即使 Windows 锁屏或熄屏也能稳定求解。
- **可选路线 B1 GUI 调试模式**：需要截取原生 NX 视口图像时，在 NX GUI 内按 `Alt+F8` 运行 `windows_agent/start_gui_bridge.py`（基于 20ms 非阻塞 Tkinter 事件泵），无缝复用同一套 16 工具协议。
- **主线程严格串行 + 队列过载保护**：后台 `ThreadingHTTPServer` 永不直接触碰 `NXOpen`，所有 `NXOpen` / `UFSession` 调用投递至 NX 主线程单消费者队列串行执行；超过最大排队深度（`MAX_QUEUE_DEPTH=4`）时返回 HTTP `503` 与当前阻塞动作耗时。
- **Mac 侧零第三方依赖 + HTTP/1.1 Keep-Alive**：纯 Python 3 标准库实现 stdio MCP 服务端，内置长连接复用与断线自动重试，直连 Tailscale 内网绕过系统 HTTP 代理，且每次调用热读取 `config.json`（改 IP/Token 无需重启客户端）。
- **标准化 5 态诊断契约**：`create_edge_blend`、`create_face_blend`、`create_chamfer` 统一返回 `OK | WARN_OK | REFUSED | SILENT_NOOP`（第 5 态 `INVALID_RESULT` 由下游 OCCT `BOPCheck` 判定），附带 7 位 `NXException.ErrorCode`、`UpdateManager.ErrorList` 与前后体积/面积/拓扑面边数 `delta`。
- **内存级 `UndoMark` 极速二分 & 未裁剪片体尸检**：
  - `bisect_edge_blend_radius`：单次 RPC 内靠 `UndoMark` 内存回滚高速二分临界失效半径 $R_{\max}$；
  - `create_face_blend(trim_option="no_trim")` + `export_file(include_sheets=true)`：导出未裁剪过渡片体，精准区分“过渡曲面求解失败”与“端盖修剪缝合失败”。
- **双引擎无人值守看门狗**：内置 `cad_mcp_watchdog.ps1` 与 `install_autostart.ps1`，支持无管理员权限注册用户级登录自启任务，同时看护 SolidWorks（`:7879`）与 Siemens NX（`:7880`）。

## 目录结构

- `server.py` / `run.sh`：Mac 侧 stdio MCP 桥接服务（纯标准库 + Keep-Alive + 绕代理 + GUI 最小 `PATH` 自适应探测 `python3`）
- `config.example.json`：配置模板（复制为 `config.json` 填入 Windows Tailscale IP 与 Token；`config.json` 已 gitignore 且每次调用热读取）
- `test_mcp.py`：Mac 侧离线端到端测试（覆盖 stdio JSON-RPC、Keep-Alive 复用，以及注入 Fake `NXOpen`/`UFSession` 的真实 `nx_http_worker.py` 全链路 16 工具验证）
- `windows_agent/nx_http_worker.py`：Windows 侧 NXOpen Python 进程内 HTTP Worker（免安装额外第三方 Python 包，直接复用 NX 内置 Python 运行时）
- `windows_agent/start_worker.ps1` / `start_worker.bat`：Windows 一键无头常驻启动脚本（首次运行自动生成 128-bit 随机 Token 写入本地 gitignored `worker_token.txt`，默认仅绑定 Tailscale IPv4，局部隔离 `UGII_BASE_DIR` 不污染全局 PATH）
- `windows_agent/start_gui_bridge.py`：可选 NX GUI 内 `Alt+F8` 启动入口（支持 `screenshot`）
- `windows_agent/cad_mcp_watchdog.ps1` / `install_autostart.ps1`：可选用户级登录自启与双引擎（SW + NX）保活看门狗

## 快速部署（3 步）

### 第 1 步：Windows 端放行 Tailscale 7880 并启动无头 Worker

1. 将 `nx_mcp/windows_agent/` 复制到 Windows（例如 `C:\nx_mcp\windows_agent\`）。**无需安装任何额外第三方 Python 包**，直接复用 NX 内置 Python 运行时。
2. 以**管理员 PowerShell**放行防火墙（仅允许 Tailscale 网段 `100.64.0.0/10` 访问 TCP `7880`）：
   ```powershell
   New-NetFirewallRule -DisplayName "NX MCP Worker (Tailscale)" `
     -Direction Inbound -Protocol TCP -LocalPort 7880 -RemoteAddress 100.64.0.0/10 -Action Allow
   ```
3. 双击 `start_worker.bat` 或在 PowerShell 运行：
   ```powershell
   .\start_worker.ps1
   ```
   - 首次运行会自动生成 32 位十六进制随机 Token 写入 `worker_token.txt`（已加入 `.gitignore`），并在终端输出 `Tailscale IPv4`、`base_url` 与 `token`。
   - 默认自动绑定至本机 Tailscale IPv4（未检测到 Tailscale 时退回 `127.0.0.1`），避免暴露至局域网；可通过环境变量 `NX_WORKER_HOST` / `NX_WORKER_PORT` / `NX_WORKER_TOKEN` / `UGII_BASE_DIR` 覆盖。
   - **可选开机自启（无需管理员权限）**：执行 `.\install_autostart.ps1` 注册用户级登录看门狗任务，自动保活 SolidWorks（`:7879`）与 NX（`:7880`）。

### 第 2 步：Mac 端初始化配置

推荐使用仓库根目录一键脚本：

```bash
./scripts/init-mac-client.sh --target nx --ip <WIN_TAILSCALE_IP> --token <TOKEN_FROM_WINDOWS>
```

或手工配置：

```bash
chmod +x run.sh test_mcp.py
cp config.example.json config.json
```

编辑 `config.json`（也可通过环境变量 `NX_MCP_URL` / `NX_MCP_TOKEN` / `NX_MCP_TIMEOUT_S` 覆盖）：

```json
{
  "base_url": "http://100.x.y.z:7880",
  "token": "<YOUR_32_HEX_TOKEN>",
  "timeout_s": 60
}
```

### 第 3 步：验证本地协议与远端连通性

```bash
# 1. Mac 侧离线端到端测试（stdio MCP + Fake NXOpen Worker 全 16 工具）
python3 test_mcp.py

# 2. 验证 Tailscale 连通性与 Windows Worker 健康状态（务必加 --noproxy '*'）
curl --noproxy '*' -sS http://100.x.y.z:7880/health
```

返回 `{"ok": true, "service": "nx-2606-worker", "mode": "headless", "busy": false, ...}` 即就绪。

> 完整的双引擎架构、Mac 代理 TUN 避坑、安全模型与 7 大 AI 客户端配置模板见上层目录：[docs/ARCHITECTURE_AND_SETUP.md](../docs/ARCHITECTURE_AND_SETUP.md)、[docs/MULTI_CLIENT_MCP.md](../docs/MULTI_CLIENT_MCP.md) 与 [SECURITY.md](../SECURITY.md)。

## 暴露的 16 个 MCP 工具

所有线性尺寸/坐标统一使用 **mm**，角度使用 **deg**，全部工具均支持可选 `timeout_s`（1~300s，默认 60s）：

### 1. 会话与文件 I/O（6 个）
- `version`：查询远端 NX 发行版（`UGII_FULL_VERSION`）、运行模式（`headless`/`gui`）、Python 版本、暂存目录与当前工作部件。
- `list_documents`：列出当前 NX 会话中所有打开的部件（`leaf`、`full_path`、`tag`、`is_work`、`is_display`）。
- `open_file`：打开或导入 `.step`/`.stp`、`.x_t`/`.x_b`、`.prt`，支持 `local_path`（Mac 自动 Base64 上传至隔离暂存目录）或 `remote_path`，支持 `close_existing` 与 `simplify_geometry`。
- `close_document`：不保存关闭当前工作部件、指定名称部件或 `close_all=true` 清空会话，并自动触发暂存目录过期清理。
- `export_file`：导出为 `step` / `step214` / `step242` / `x_t` / `prt` / `stl`，自动回传至 Mac `local_path` 和/或落盘 Windows `remote_path`，支持 `include_sheets=true`（用于导出未裁剪片体做失败尸检）。
- `screenshot`：截取 NX 视口 PNG（需在 GUI 模式 `start_gui_bridge.py` 下运行；无头 B2 模式会返回清晰的替代建议）。

### 2. 拓扑检测、特征与无头网格（3 个）
- `inspect_body`：提取实体（及可选片体）的体积（`mm³`）、表面积（`mm²`）、质心、包围盒、面/边计数，以及每条边的几何指纹（曲线类型、起/中/终点坐标、长度、相邻面类型）。
- `list_features`：列出当前部件的特征树（名称、类型、Tag、抑制状态）及会话 `UpdateManager.ErrorList`。
- `get_tess_triangles`：通过 `UFSession.Facet` 直接在无头模式下提取轻量三角网格，无需 STEP 中转，支持 `surface_dist_tol_mm`、`include_sheets`、`max_triangles`，并自动调用 `uf.Obj.DeleteObject` 释放 Facet 模型。

### 3. 圆角、倒角、特征编辑与诊断（5 个）
- `create_edge_blend`：按 3D 毫米点坐标（`AskMinimumDist` 最近边匹配）或 1-based 边索引创建常半径 `EdgeBlend`；支持显式 `cliff_edge_points`/`cliff_edge_indices`（`EdgeBlendBuilder.CliffEdges`）、8 种 `overflow_option`、`blend_order`（`convex_first`/`concave_first`）、`tangent_propagation`、`tolerance_mm`、`remove_self_intersection`、`patch_complex_geometry`、`limit_failing_areas`、`rollback_on_fail` 与 `dry_run`；返回 5 态诊断、7 位错误码及 `delta`。
- `bisect_edge_blend_radius`：单次 RPC 内借助 `UndoMark` 内存回滚高速二分探测临界半径 $R_{\max}$（返回 `bracketed`、`r_max_ok_mm`、`r_min_fail_mm`、`gap_mm` 及完整 `probes` 轨迹）。
- `create_face_blend`：按两组面（点坐标或 1-based 索引）创建 `FaceBlend`；默认 `trim_option="no_trim"` 输出未裁剪过渡片体用于失败尸检，亦支持 `trim_input` / `trim_all` 及双侧法向翻转。
- `create_chamfer`：创建倒角特征，支持 `symmetric` / `two_offsets` / `offset_and_angle` 三种参数化模式、`edges_along_faces` / `faces_and_trim` 偏移方式、`reverse_offsets`、`tangent_propagation`、`rollback_on_fail` 与 `dry_run`，返回标准 5 态诊断与 `delta`。
- `modify_feature`：按特征名执行 `suppress`、`unsuppress` 或 `delete`（经 `UpdateManager.AddObjectsToDeleteList` + `DoUpdate` 更新模型）。

### 4. 状态快照与高级脚本（2 个）
- `undo_mark`：管理命名 `UndoMark`（`list` / `set` / `undo_to` / `delete`、`delete_after`），实现毫秒级内存快照与无损回滚。
- `run_python`：在 NX 主线程上下文中执行任意 Python 代码，预注入 `session`、`uf`、`work_part`、`NXOpen`、`NXOpen_UF`、`NXOpen_Features` 以及 `helpers`（`inspect_body`、`resolve_edges`、`resolve_faces`、`stage_path`、`collect_update_errors`），将结果赋给 `result` 即以 JSON 返回。

## `run_python` 实战避坑要点

1. **修改特征/参数后必须显式 `DoUpdate`**：通过 `NXOpen` Builder 或表达式修改模型后，务必调用 `mark = session.SetUndoMark(...)` + `session.UpdateManager.DoUpdate(mark)`，再核对体积与面数变化，避免读到未更新的旧缓存。
2. **用完 Builder 务必 `Destroy()`**：在 `finally:` 中调用 `builder.Destroy()`，防止常驻无头进程句柄累积。
3. **无头模式安全关停**：除 `Ctrl+C` 外，还可向 Worker 发送鉴权请求 `POST /shutdown` 优雅释放许可并退出。
