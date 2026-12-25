# 模块 03 · Siemens NX / Parasolid 白盒探针与 `PK_FACE_change` 溯源

> 本模块固化了在 Siemens NX（已实测 NX 2606 / Parasolid）上对直接建模（移动面 / 偏置区域 / 替换面）、相切面收集器、周边圆角识别及实体布尔执行白盒抓包的黄金配方。配套零依赖可执行脚本位于 [../scripts/nx_pk_face_change_probe.py](../scripts/nx_pk_face_change_probe.py)。

---

## 1. 适用范围与触发边界

- **何时加载本模块**：
  - 需要确认 NX 直接建模（Move Face / Offset Region / Replace Face / Delete Face）底层到底调了 `PK_FACE_change` 还是外部 `PK_BODY_boolean_2` / `PK_FACE_boolean_2`；
  - 需要拿到任意局部建模或布尔操作中**真正参与求交、裁剪、删除、分裂、改边的全量面清单**；
  - 需要探明 NX 如何查找周围相切面、自动吸附周边圆角或筛选多体布尔目标。
- **观测边界（必须如实声明）**：
  - `PK_DEBUG` 记录的是 **NX ↔ Parasolid 导出接口边界层**的全部 `PK_*` 调用、参数、选项位与实体流；
  - `PSKERNEL.dll` 内部私有函数（如 `check_fa_fa` 宽相空间树粗筛中「测过包围盒但未撞上」的候选面）不走 `PK_*` 导出边界，需通过耗时对照实验间接反推。
- **只读红线**：绝不绕过 NXOpen 直接调用修改拓扑的写类 `PK_*` 接口；仅允许通过 `ctypes` 绑定只读查询（`PK_ENTITY_ask_identifier` 等）与 `PK_DEBUG_report_start/stop` 录播开关。

---

## 2. 固化的 3 通道黄金配方（无需依赖 `PK_REPORT_ask` / `PK_BB_output_events`）

在 2,000 孔（`6,010` 面）移动面撞孔实测中已证实：当 `PK_FACE_change` 正常成功（`results.status = 21450`）时，**`PK_REPORT_ask` 与 `PK_BB_output_events` 均返回 `0` 条记录**；单看内部嵌套回调也会遗漏纯改边邻面（如 `PLATE_TOP`/`PLATE_BOT`）和部分子面。

因此统一固化为以下 **3 通道融合配方**（封装于 `probe_pk_face_change_whitebox`）：

| 通道 | 数据来源 | 精确给出什么 | 不可替代之处 |
| :--- | :--- | :--- | :--- |
| **通道 1 · 入口抓包** | `PK_DEBUG` 中 `PK_FACE_change` `<ReceivedArguments>` + 前置 `PK_FACE_identify_blends_2` + 外部布尔计数 | 显式送入 `faces_array` 的面（是否含自动吸附的周边圆角）、`ops[]` 操作类型与参数、`check_fa_fa` / `repair_fa_fa` / `grow_cb` / `trim_cb` 开关、外部 `PK_BODY_boolean_2` 调用次数 | 区分「NX 上层预筛」还是「Parasolid 内核内部处理」 |
| **通道 2 · 出口 `tracking`** | 严格 `<Function>` 嵌套深度追踪后的 `PK_FACE_change` `<ReturnedArguments>` | 全部 `track_records[i]`：`original_topols`（原面 `ps_tag`）→ `product_topols`（新面 `nodeID`）的一对一 / 一对多分裂演化账本 | 唯一能精确追踪「哪张原面劈出了哪几张新面」的内核权威输出 |
| **通道 3 · 前后全量拓扑差集** | `UndoMark` 回滚前采集全模型 `ps_tag` + 邻接边集合 + BBox | 5 态分类：`deleted`（整删）、`created`（新建）、`edge_changed`（改边/改环）、`bbox_only`（纯延伸）、`untouched`（零触碰） | 补全 `tracking` 不记录的纯吞并删面与纯改边邻面，汇总出 100% 无遗漏的 `participating_orig_roles` |

---

## 3. 标准作业步骤（SOP）

### 步骤 1 · 构建 PRE 映射并清理残留会话
1. 绑定已加载的 `pskernel.dll`，先 `try: ps.PK_DEBUG_report_stop()` 清理可能残留的调试会话（否则二次启动会抛 `0xe06d7363` SEH 异常）。
2. 在操作前构建全模型 `pre_ps[ps_tag]`（`uf.Ps.AskPsTagOfObject`）与 `pre_nid[pk_id]`（`PK_ENTITY_ask_identifier`，严格对应 XML 里的 `nodeID`）双表，并记录每张面的 `edges`（`PK_EDGE_t` 集合）与 `bbox`。

### 步骤 2 · 开启 `PK_DEBUG` 执行操作并先采 POST 再回滚
1. 先设置 `UndoMark`，关闭 Parasolid journalling（若原本开启），调用 `PK_DEBUG_report_start`（`o_t_version=1, transmit_parts=0, output_as_journal=0, output_binary_parts=0`）。
2. 执行 `commit_fn()`（如 `builder.CommitFeature()`），立刻 `PK_DEBUG_report_stop()` 并恢复 journalling。
3. **关键顺序**：**必须在 `UndoToMark` 之前**采集 `post_ps` 与 `post_nid` 表，否则新建面的 `nodeID` 无法反查出几何类型与包围盒。

### 步骤 3 · 单遍流式深度解析与安全清理
1. 按行流式扫描 `PK_DEBUG` XML，维护 `PK_FACE_change` 的 `<Function>` / `</Function>` **嵌套深度计数器**（`depth == 1` 时抓取 `ReceivedArguments` 和真正的 `ReturnedArguments`，绝不在内层回调的第一个 `</Function>` 提前截断）。
2. 解析 `track_records[i]` 时，`original_topols` 走原始整数 `ps_tag` 查 `pre_ps`，`product_topols` 走 `nodeID` 查 `post_nid`。
3. `finally:` 保证停用 `PK_DEBUG`、销毁 Builder、回滚 `UndoMark` 并删除临时 XML（2,000 孔级别可达 ~300 MB）。

---

## 4. NX 2606 实测机制速查（找相切面 / 周边圆角 / 布尔面）

1. **相切选面器（`ScRuleFactory.CreateRuleFaceTangent`）**：
   - 纯拓扑 BFS：`PK_FACE_ask_edges`（按面取边）→ **`PK_EDGE_is_smooth`**（逐边由 Parasolid 判 G1 光顺）→ 仅对光顺边调 `PK_EDGE_ask_faces` 跨边入队；零暴力曲面采样。
2. **同步建模单面移动带周边相切圆角（即使 `UseFindRelated = False`）**：
   - 先调 **`PK_FACE_identify_blends_2` (`ident_type=22244`)** 识别附着在移动面边界上的邻接圆角链及双侧支撑面，再递归复核（`ident_type=22240`）；
   - **不走 `PK_FACE_delete_blends` + 重倒圆角**（均 `0` 次），而是把识别出的相切圆角面自动扩充进同一次 `PK_FACE_change` 的 `faces_array` 中：主动面给 `op_type=22063`（`op_param.transform`），相切圆角面给 **`op_type=22065`（`op_opts.blend`，`radius=0.0` 表示保持原半径原位随动重算，且 `ps_tag` 保持不变）**。
3. **同步建模面查找器（`UseFindRelated = True`）**：
   - 额外扫描实体面（`PK_BODY_ask_faces`），提取解析曲面（`PK_FACE_ask_oriented_surf`）、距离关系（`PK_GEOM_range`）、边光顺（`PK_EDGE_is_smooth`）、邻面（`PK_FACE_ask_faces_adjacent`）与圆角识别（`PK_FACE_identify_blends/_2`）构建实时关联图。
4. **实体布尔（`BooleanFeature` / `Block/Extrude Subtract`）**：
   - 多体场景下体级粗筛靠 **`PK_TOPOL_find_box`** 查各体包围盒；
   - 进入布尔求解时，NX 直接将整包 Target Body 与 Tool Body 送入 **`PK_BODY_boolean_2`**（`selected_topolset.n_selectors = 0`，不调 `PK_FACE_boolean_2`），面级碰撞筛选完全由 `PK_BODY_boolean_2` 内部空间树完成。

---

## 5. 反模式与高频避坑清单

- **避免**：在 `PK_FACE_change` XML 解析中遇到第一个 `</Function>` 就退出循环 —— **后果**：会被内部嵌套回调截断，漏掉真正末尾的 `ReturnedArguments` 与 `tracking`。
- **避免**：只查 `PK_REPORT_ask` 或 `PK_BB_output_events` 企图拿碰撞面清单 —— **实测**：正常成功时两者均返回 `0` 条。
- **避免**：仅用 `nodeID` 去匹配 `track_records.original_topols` —— **实测**：`original_topols` 存的是整数 `ps_tag`，而 `product_topols` 存的是 `<File nodeID="...">`。
- **避免**：使用正则 `<PK_... funcIndex=` 匹配 XML —— **实测**：Parasolid XML 固定格式为 `<Function name="PK_..." funcIndex="...">`。
