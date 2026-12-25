# 模块 04 · SolidWorks 进程内白盒探针（`PK_DEBUG` + `PartDoc` 事件 + 回滚快照）

> 本模块固化了在 **SOLIDWORKS（已实测 SW 2026 / 34.3.2 / PSKERNEL 37.01.250）** 上打通与 Siemens NX 同等级白盒观测的 **3 通道黄金配方**，覆盖 Parasolid `PK_DEBUG` 边界录播、`PartDoc` 主线程事件流捕获、特征级 `.x_b`/`.x_t` 回滚快照及 Mac 侧离线链路解析。
>
> - Windows 进程内探针源码与编译/卸载脚本：[../../../../solidworks_mcp/pk_probe/](../../../../solidworks_mcp/pk_probe/)
> - Mac 侧离线轨迹解析工具链：[../scripts/pk_trace_parser.py](../scripts/pk_trace_parser.py) · [pk_trace_parts.py](../scripts/pk_trace_parts.py) · [pk_model_dump.py](../scripts/pk_model_dump.py) · [pk_chain.py](../scripts/pk_chain.py) · [pk_fix_blends_io.py](../scripts/pk_fix_blends_io.py)

---

## 1. 适用范围与触发边界

- **何时加载本模块**：
  - 需要探明 SolidWorks 任意特征（圆角、倒角、薄壁拉伸、异型孔、阵列、镜像、布尔等）底层到底调用了哪些 `PK_*` 接口、先后顺序、完整参数与选项位；
  - 需要捕获 SolidWorks 特征创建 / 重建 / 撤回期间的 `DPartDocEvents_Event` 精确事件序列、尺寸变更与子特征挂接过程；
  - 需要拿到任意特征执行前后的原生 Parasolid `.x_b` / `.x_t` 拓扑快照，并与 `PK_DEBUG` XML 的 `nodeID` 做 1:1 边面差异核对；
  - 需要对同一零件在同一条边上做 **SolidWorks vs Siemens NX** 的 Parasolid 级白盒对齐比较（可与 [模块 03](./03-nx-pk-debug-whitebox-probe.md) 联动）。
- **观测边界（必须如实声明）**：
  - `PK_DEBUG` 仅记录 **SolidWorks ↔ `PSKERNEL.dll` 导出边界层**的调用与属性回调；单个内核调用内部（例如 `PK_BODY_fix_blends` 内部的求交/裁剪/缝合步骤）本身是黑盒，需结合前后态拓扑差异与嵌套属性回调进行客观推断并明确区分“实测事实”与“推断”。
- **只读红线**：
  - 探针插件**严禁调用任何修改拓扑的写类 `PK_*` 接口**，也禁止在回调中调用 `PumpWaitingMessages`；所有建模动作必须经 SolidWorks 官方 COM API 发起。

---

## 2. 为什么必须走 `ISwAddin` + HKLM + `Control.BeginInvoke`

与 Siemens NX 不同，`solidworks_mcp` 的 Windows Worker 是**跨进程 COM 客户端**，历史上踩过的 3 个关键坑已全部封装进本套件：

1. **不能用 `ISldWorks.RunMacro2` 加载普通 .NET DLL**：SW 会拒绝加载并阻塞 Worker 的 STA 线程。
2. **提权进程忽略 HKCU COM 注册**：当 `SLDWORKS.exe` 与 Worker 以管理员权限运行时，只写 `HKCU` 注册表无法被加载，必须写入 **64 位 `HKLM`**（`CLSID` + `SOFTWARE\SolidWorks\Addins` + `AddInsStartup`）。
3. **跨线程调用必须切回 SW 主线程**：插件必须在 `ConnectToSW` 中调用 `app.SetAddinCallbackInfo2(0, this, Cookie)`，并在主线程初始化一个隐藏 `System.Windows.Forms.Control` 句柄，对外暴露的 COM 方法统一通过 `ui.BeginInvoke(...)` 切回 SW 主线程执行，达到与 NX Journal 等价的进程内线程环境。

---

## 3. 固化的 3 通道白盒架构

| 通道 | 组件 / CLSID | 采集内容 | 关键能力与产出 |
| :--- | :--- | :--- | :--- |
| **通道 1 · `PK_DEBUG` 接口录播** | `PkProbeAddin4.cs`<br/>`{7E3A9C41-5B2D-4F6A-9D18-2C4E8A1B6F06}` | `PSKERNEL.dll` 导出边界全部 `PK_*` 调用、参数、嵌套属性回调及可选内嵌模型快照 | `Start(key, transmit=0\|1)` 自动保存/关闭并还原 `PK_SESSION_ask/set_journalling`；`transmit=1` 将 `.x_b` Base64 写入 XML |
| **通道 2 · `PartDoc` 事件流** | `PkProbeAddin6.cs`<br/>`{7E3A9C41-5B2D-4F6A-9D18-2C4E8A1B6F08}` | 22 项 `DPartDocEvents_Event`（`AddItemNotify`、`ConfigurationChangeNotify`、`DimensionChangeNotify`、`Regen*`、`Undo*` 等） | 反查新特征 ID/子特征树与变更的 `IDimension`/`IDisplayDimension`；支持 `Mark(label)` 分段打标与 `DumpEvents`/`SaveEvents` |
| **通道 3 · 特征回滚快照** | `sw_rollback_snapshot.py`（在 `solidworks.run_python` 中执行） | 逐特征 `EditRollback(4, name)` 导出的 `.x_b` / `.x_t`、MD5 指纹及面/边计数 | `.x_b` 中的 `node_id` 与 `PK_DEBUG` XML 的 `nodeID` 严格一致；`finally` 保证复位回滚条 |

---

## 4. 标准作业步骤（SOP）

### 步骤 1 · Windows 端一次性编译与注册（管理员 PowerShell）
```powershell
cd C:\sw_mcp\pk_probe
python register_sw_probes.py --out-dir C:\sw_mcp\pk_probe
```
脚本自动定位 64 位 `csc.exe`、`RegAsm.exe` 与 SolidWorks Interop DLL，编译 `PkProbeAddin4.dll` 与 `PkProbeAddin6.dll` 并写入 HKLM/HKCU 64 位注册表。

### 步骤 2 · 通过 `solidworks.run_python` 录制并采集前后快照
1. **加载探针并核验主线程**：
   ```python
   sw.LoadAddIn(r"C:\sw_mcp\pk_probe\PkProbeAddin4.dll")
   pk = sw.GetAddInObject("{7E3A9C41-5B2D-4F6A-9D18-2C4E8A1B6F06}")
   info = pk.Info()  # 确认 module=...PSKERNEL.dll, start_addr=True, stop_addr=True
   ```
2. **在 `try / finally` 中包夹目标特征操作**：
   - `pk.Start(r"C:\sw_mcp\pk_probe\case_trace", 1)`（不需要内嵌 `.x_b` 时传 `0`，文件体积更小）；
   - 如需同步观察特征管理器/尺寸事件，同时 `ev = sw.GetAddInObject("{7E3A9C41-5B2D-4F6A-9D18-2C4E8A1B6F08}")` → `ev.AttachActive()` → `ev.Mark("BEGIN:OP")`；
   - 执行建模操作后在 `finally:` 中务必调用 `pk.Stop()`（否则后续启动会冲突且残留录播开关）。
3. **导出操作前后 `.x_b`（或运行 `sw_rollback_snapshot.py`）**：
   - 推荐在 Windows 侧用 `gzip` 压缩大型 XML（29 MB XML 压缩后通常 < 2 MB）再回传至 Mac。

### 步骤 3 · Mac 侧离线流式解析与拓扑差异对齐
1. **流式拆解轨迹（零第三方依赖）**：
   ```bash
   python3 scripts/pk_trace_parser.py trace.xml.gz \
     --focus PK_EDGE_set_blend_constant,PK_BODY_fix_blends,PK_FACE_change \
     --out-dir out/
   ```
   产出 `<stem>.calls.jsonl`（全顶层操作索引）、`<stem>.focus.json`（焦点调用完整参数树与前后窗口查询计数）与 `<stem>.report.md`。
2. **提取内嵌模型快照（当 `transmit=1` 时，零第三方依赖）**：
   ```bash
   python3 scripts/pk_trace_parts.py trace.xml.gz out/parts/
   ```
3. **对齐 XT `node_id` 几何语义并生成带注释调用链**（需可选依赖 `pip install parasolid-kit`）：
   ```bash
   python3 scripts/pk_model_dump.py before.x_b --focus edge:145,face:88
   python3 scripts/pk_chain.py trace.xml.gz --from 42900 --to 46500 \
     --model before.x_b --model after.x_b --out out/chain.md --json out/chain.json
   python3 scripts/pk_fix_blends_io.py --focus out/trace.focus.json --call-index -1 \
     --before before.x_b --after after.x_b --out-dir out/ --name fix_blends_final
   ```

### 步骤 4 · 卸载与现场清理（实验结束后按需执行）
```powershell
python C:\sw_mcp\pk_probe\unregister_sw_probes.py
```

---

## 5. SW 2026（PSKERNEL 37.01.250）实测机制速查

1. **常半径圆角调用链路与 NX 的异同**：
   - 公开求交 / 缝合 / 布尔接口（`PK_BODY_boolean_2`、`PK_FACE_change` 等）在常规圆角中均为 `0` 次；
   - 固定序列为：`BLEENQ`（邻边圆角查询）→ `PK_EDGE_set_blend_constant`（仅声明半径/选项，不新建任何拓扑实体）→ `PK_EDGE_find_g1_edges`（寻找 G1 相切候选链）→ 只读属性遍历 → **`PK_BODY_fix_blends`**（黑盒一次性完成求交、裁剪与缝合，并触发嵌套属性回调暴露中间派生顺序）→ `CHCKEN` 检查 → `PK_PMARK_goto` 往返前后书签提取新增/修改/删除清单 → `PK_TOPOL_render_facet` 与 `MASSPR`。
2. **多次试做与提交态**：
   - 一次 `create_fillet` 在轨迹中可能包含多对 `set_blend_constant` + `fix_blends`（预览试做 + 历史重建）；只有**最后一对（提交态）**的新增实体 `nodeID` 与最终导出的 `.x_b` 严格一致。
3. **会话参数基线**：
   - 每次 `PK_DEBUG` 报告头部会一次性回放约 280 条 `PK_SESSION_set_*`，可直接提取为 SolidWorks 的 Parasolid 内核全局参数基线。

---

## 6. 反模式与高频避坑清单

- **避免**：录制期间不做函数名过滤直接全文展开 XML —— **实测**：单次圆角可录到 `60,000+` 条调用（~29 MB），其中绝大多数是 `PK_ENTITY_is` / `PK_ATTRIB_*` 只读查询，必须用流式解析器折叠查询群。
- **避免**：对 `Extension.SaveAs` 传 Python `None` 作为第 4 个空 COM 参数 —— **实测**：会直接报「类型不匹配」，必须传 `VARIANT(pythoncom.VT_DISPATCH, None)`。
- **避免**：未在 `finally:` 中调用 `pk.Stop()` 或重复在普通权限下注册 Addin —— **实测**：残留会话会导致下次 `PK_DEBUG_report_start` 异常；HKCU 注册会被提权 SW 静默忽略。
- **避免**：将 `vendor-parasolid-kit`、编译产物 `.dll` 或原始大体积 `.xml` 轨迹提交到代码仓 —— **规范**：仅保留源码与脱敏后的精简报告，通过 `pip install parasolid-kit` 按需安装解析库。
