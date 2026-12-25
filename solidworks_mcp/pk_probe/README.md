# SolidWorks In-Process White-Box Probe Kit (`solidworks_mcp/pk_probe/`)

> 已在 **SOLIDWORKS 2026 (34.3.2, PSKERNEL 37.01.250)** 上完成全链路实测验证，实现与 Siemens NX 同等级的 Parasolid `PK_DEBUG` 接口层白盒抓包，并扩展了 **PartDoc 主线程事件探针** 与 **特征级回滚 `.x_b`/`.x_t` 快照通道**。

## 为什么需要进程内 `ISwAddin`？

与 Siemens NX（`run_journal.exe` 内置 Python 与 `pskernel.dll` 同进程）不同，SolidWorks 的 `sw_http_worker.py` 是**跨进程 COM 客户端**，无法直接获取 `SLDWORKS.exe` 进程内已加载的 `PSKERNEL.dll` 句柄，且：
1. 普通 .NET DLL 无法经 `RunMacro2` 运行（SW 拒绝加载并阻塞 Worker STA 线程）；
2. 提权运行的 `SLDWORKS.exe` 会忽略 `HKCU` 下的 COM 注册；
3. 跨线程直接调用 `PK_DEBUG` 或订阅 `DPartDocEvents_Event` 会触发崩溃或漏事件。

因此本套件通过 **C# `ISwAddin` + HKLM 64-bit COM 注册 + `SetAddinCallbackInfo2(0, this, Cookie)` + `Control.BeginInvoke` 切回 SW 主线程** 打通进程内白盒通道，Worker 侧通过 `sw.GetAddInObject(CLSID)` 零侵入远程调用。

## 三通道组成

| 文件 | 通道 / 角色 | 核心能力 |
| :--- | :--- | :--- |
| `PkProbeAddin4.cs` | **通道 1 · `PK_DEBUG` 录播探针** (`{7E3A9C41-5B2D-4F6A-9D18-2C4E8A1B6F06}`) | 仅调用只读查询与 `PK_DEBUG_report_start/stop`，支持 `transmit_parts=0\|1` 内嵌 Parasolid 快照，自动保存/恢复 `PK_SESSION_ask/set_journalling` |
| `PkProbeAddin6.cs` | **通道 2 · `PartDoc` 事件探针** (`{7E3A9C41-5B2D-4F6A-9D18-2C4E8A1B6F08}`) | 进程内主线程订阅 22 项 `DPartDocEvents_Event`（`AddItemNotify` 子特征树、`ConfigurationChangeNotify` 尺寸/特征反查、`Regen`、`Undo` 等），支持 `Mark`/`DumpEvents`/`SaveEvents` |
| `sw_rollback_snapshot.py` | **通道 3 · 特征回滚拓扑快照** | 在 `solidworks.run_python` 中逐特征 `EditRollback(AfterFeature)` 导出 `.x_b`/`.x_t`（`node_id` 与 `PK_DEBUG` XML 的 `nodeID` 严格对齐），`finally` 自动复位回滚条 |
| `register_sw_probes.py` | **Windows 一键编译与注册** | 调用 64 位 `csc.exe` 编译并经 `RegAsm /codebase` + HKLM/HKCU 写入 SolidWorks Addin 键 |
| `unregister_sw_probes.py` | **Windows 全量清理卸载** | 清除 HKCU/HKLM 64 位注册表中所有探针 GUID（含早期原型 `F03`–`F08`）与 ProgID |

## 只读安全红线

- 所有探针代码**严禁调用任何修改拓扑的 `PK_*` 写接口**，亦不调用 `PumpWaitingMessages`；
- 所有建模操作仍严格通过 SolidWorks 官方 COM API 执行，探针仅负责录播、事件旁路与只读查询。

## 快速部署与使用

### 1. Windows 管理员权限编译并注册

将本目录复制到 Windows（例如 `C:\sw_mcp\pk_probe\`），以**管理员 PowerShell**执行：

```powershell
cd C:\sw_mcp\pk_probe
python register_sw_probes.py --out-dir C:\sw_mcp\pk_probe
```

### 2. 通过 `solidworks.run_python` 调用示例

```python
# 通道 1：PK_DEBUG 录播（transmit=1 会将模型快照 base64 内嵌进 XML）
sw.LoadAddIn(r"C:\sw_mcp\pk_probe\PkProbeAddin4.dll")
pk = sw.GetAddInObject("{7E3A9C41-5B2D-4F6A-9D18-2C4E8A1B6F06}")
print(pk.Info())
print(pk.Start(r"C:\sw_mcp\pk_probe\trace_case1", 1))
try:
    # ... 执行目标 SolidWorks 建模操作 ...
    pass
finally:
    print(pk.Stop())

# 通道 2：PartDoc 22 项事件流捕获
sw.LoadAddIn(r"C:\sw_mcp\pk_probe\PkProbeAddin6.dll")
ev = sw.GetAddInObject("{7E3A9C41-5B2D-4F6A-9D18-2C4E8A1B6F08}")
print(ev.AttachActive())
ev.Mark("BEGIN:FILLET")
# ... 执行建模操作 ...
ev.Mark("END:FILLET")
logs = ev.DumpEvents()
ev.Detach()
```

### 3. Mac 侧离线解析（配合统一 Skill 模块 04）

抓到的 `.xml`（推荐 gzip 压缩后回传 Mac）与回滚 `.x_b` 可直接交给 `agent-kit/skills/cad-geometry-modeling/scripts/` 下的离线分析工具链处理：
- `pk_trace_parser.py`：流式嵌套感知解析（零第三方依赖），生成 `.calls.jsonl` / `.focus.json` / `.report.md`；
- `pk_trace_parts.py`：从 `transmit_parts=1` 轨迹提取去重后的内嵌 `.x_b`/`.x_t` 快照（零第三方依赖）；
- `pk_model_dump.py` / `pk_chain.py` / `pk_fix_blends_io.py`：对齐 XT `node_id` 几何语义并输出调用链与前后拓扑 SVG 差异图。

完整 SOP、实测结论与避坑清单见 [模块 04 · SolidWorks 白盒探针 SOP](../../agent-kit/skills/cad-geometry-modeling/modules/04-sw-pk-debug-whitebox-probe.md)。

### 4. 清理与卸载

```powershell
python C:\sw_mcp\pk_probe\unregister_sw_probes.py
# 退出 SolidWorks 后可直接删除 C:\sw_mcp\pk_probe\
```
