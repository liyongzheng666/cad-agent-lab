# Changelog / 更新说明

All notable changes to **CAD-Agent-Lab** are documented in this file.

## [v0.4.0] - 2026-12-25

### Added — Dual-Kernel Parasolid White-Box Probe Suite (Siemens NX + SolidWorks)
- **SolidWorks In-Process White-Box Probe Kit (`solidworks_mcp/pk_probe/`)**:
  - **Channel 1 — `PkProbeAddin4.cs` (`PK_DEBUG` Recorder)**: Read-only C# `ISwAddin` (`{7E3A9C41-5B2D-4F6A-9D18-2C4E8A1B6F06}`) registered in 64-bit HKLM with `SetAddinCallbackInfo2` and `Control.BeginInvoke` SW main-thread marshalling; exposes `Ping()`, `Info()`, `Start(key, transmit)` (`transmit_parts=0|1` with automatic `PK_SESSION_ask/set_journalling` save/restore), and `Stop()` to out-of-process `solidworks.run_python` via `sw.GetAddInObject`.
  - **Channel 2 — `PkProbeAddin6.cs` (`PartDoc` Event Probe)**: Read-only C# `ISwAddin` (`{7E3A9C41-5B2D-4F6A-9D18-2C4E8A1B6F08}`) subscribing to 22 `DPartDocEvents_Event` callbacks strictly on the SW main thread (`AddItemNotify` with feature/sub-feature tree inspection, `ConfigurationChangeNotify` with `IDimension`/`IDisplayDimension`/`IFeature` introspection, `DimensionChangeNotify`, `Regen*`, `Undo*`, plus `Mark`, `DumpEvents`, and `SaveEvents`).
  - **Channel 3 — `sw_rollback_snapshot.py`**: Feature-level `EditRollback(4, name)` `.x_b`/`.x_t` exporter with MD5 fingerprints, `VARIANT(VT_DISPATCH, None)` COM handling, and guaranteed rollback restoration in `finally`.
  - **One-Command Windows Lifecycle**: Added `register_sw_probes.py` (64-bit `csc.exe` build + `RegAsm /codebase` + HKLM/HKCU SolidWorks Addin keys) and `unregister_sw_probes.py` (clean teardown across legacy and current GUIDs `F03`–`F08`).
- **Unified Skill Hub Modules 03 & 04 (`agent-kit/skills/cad-geometry-modeling/`)**:
  - **Module 03 — NX / Parasolid `PK_FACE_change` 3-Channel Probe (`modules/03-nx-pk-debug-whitebox-probe.md` + `scripts/nx_pk_face_change_probe.py`)**: Fuses `PK_DEBUG` entry capture, depth-aware exit `tracking` decode (`ps_tag` → `nodeID`), and pre/post full-model topology 5-state diffing.
  - **Module 04 — SolidWorks In-Process White-Box Probe SOP (`modules/04-sw-pk-debug-whitebox-probe.md`)**: Codifies deployment, 3-channel capture, verified SW 2026 (`PSKERNEL 37.01.250`) call-chain findings, and anti-patterns.
  - **Offline Parasolid Trace Analysis Toolkit (`scripts/`)**: Added zero-dependency streaming `pk_trace_parser.py` and `pk_trace_parts.py` (embedded `plm:XTData` extractor), plus `pk_model_dump.py`, `pk_chain.py`, and `pk_fix_blends_io.py` (optional `parasolid-kit` B-Rep `node_id` alignment & isometric SVG wireframes).
- **Installer & Hygiene Sync**: Updated `scripts/install-skills.sh` to validate Modules `03`–`04` and compile all new helper scripts; updated `.gitignore`, `README.md`, `README_EN.md`, `agent-kit/README.md`, and `solidworks_mcp/README.md`.

## [v0.3.0] - 2026-12-21

### Added — Unified Geometric Modeling Skill Hub (`agent-kit/skills/cad-geometry-modeling/`)
- **Progressive-Disclosure Hub Architecture**: Consolidated current and future CAD/geometry modeling capabilities under a single master skill (`cad-geometry-modeling/SKILL.md`) with on-demand `modules/`, reusable `references/`, executable `scripts/`, and an extension template (`modules/_MODULE_TEMPLATE.md`).
- **Module 01 — Offline HTML Research Report Style & Visualization Spec (`modules/01-html-research-report.md`)**:
  - Codified the zero-CDN industrial precision HTML report system distilled across multi-repo CAD research reports (5 archetypes: `probe`, `anatomy`, `benchmark`, `dashboard`, `workbench`).
  - Bundled reusable reference assets under `references/html-report/`: standardized CSS tokens & fixed engine/metric semantic palette (`design-tokens.css`), zero-dependency Canvas 2D synchronized multi-viewport 3D B-Rep viewer (`canvas-3d-viewer.js`), 1:1 world-coordinate 2D engineering anatomy SVG toolkit (`svg-2d-anatomy.js`), and archetype selection + delivery checklist (`archetypes-and-checklist.md`).
  - Added zero-dependency Python helpers: `scripts/scaffold_html_report.py` (5-archetype HTML generator) and `scripts/check_html_report.py` (automated source-suffix redline, credential/IP/path sanitization, zero-CDN, and structure gate).
- **Module 02 — Cross-Kernel Verification & Obsidian Workflow (`modules/02-cross-kernel-obsidian-workflow.md`)**:
  - Unified the previous `cad-obsidian-workflow` 5-phase F-O-D-I-K loop (SolidWorks/NX MCP + Obsidian 4-artifact + JSON Canvas 1.0) into the hub skill while retaining `agent-kit/skills/cad-obsidian-workflow/` as a backwards-compatible legacy alias.

### Changed — Single-Flow MCP + Skill Onboarding
- **New `scripts/install-skills.sh`**: One-command idempotent installer supporting `--mode symlink|copy`, `--clients all|antigravity|agents`, `--clean-legacy`, `--uninstall`, and `--verify-only`. Symlink mode ensures `git pull` automatically propagates new geometry modeling modules without reinstallation.
- **Enhanced `scripts/init-mac-client.sh`**: Integrated unified skill installation as Step `[6/6]` of Mac onboarding, adding `--skills-only`, `--skip-skills`, `--skill-mode`, and `--clean-legacy-skills` flags.

## [v0.2.0] - 2026-12-16

### Added — Siemens NX Remote MCP (`nx_mcp/`, `:7880`, 16 Tools)
- **Route B2 Persistent Headless Daemon (`run_journal.exe`)**: Single license checkout, zero GUI modal interference, reuses NX's bundled Python runtime with zero extra pip installs, strictly serializes `NXOpen`/`UFSession` calls on NX's main thread.
- **Optional Route B1 GUI Bridge (`start_gui_bridge.py`)**: Launchable via `Alt+F8` inside NX GUI with a 20ms non-blocking Tkinter event pump to unlock native `screenshot`.
- **16 Standardized MCP Tools**:
  - Session & I/O: `version`, `list_documents`, `open_file` (`.step`/`.stp`/`.x_t`/`.x_b`/`.prt` with Base64 upload), `close_document` (`close_all`), `export_file` (`step`/`step214`/`step242`/`x_t`/`prt`/`stl`, `include_sheets`), `screenshot`.
  - Inspection & Headless Mesh: `inspect_body`, `list_features`, `get_tess_triangles` (`UFSession.Facet` + `uf.Obj.DeleteObject` cleanup).
  - Blending, Chamfering & Feature Ops: `create_edge_blend` (5-state diagnostics, `CliffEdges`, 8 `overflow_option` modes, `dry_run`, `rollback_on_fail`), `bisect_edge_blend_radius` (single-RPC in-memory `UndoMark` binary search for $R_{\max}$), `create_face_blend` (default `no_trim` untrimmed sheet-body autopsy), `create_chamfer` (`symmetric` / `two_offsets` / `offset_and_angle`), `modify_feature` (`suppress` / `unsuppress` / `delete`).
  - Snapshots & Scripting: `undo_mark`, `run_python`.
- **Dual-Worker Tailscale Watchdog & Autostart**: Added `nx_mcp/windows_agent/cad_mcp_watchdog.ps1` and `install_autostart.ps1` (no admin required) to monitor and auto-restart both SolidWorks (`:7879`) and Siemens NX (`:7880`).
- **Offline End-to-End Verification (`nx_mcp/test_mcp.py`)**: Exercises stdio JSON-RPC, Keep-Alive, and the real `nx_http_worker.py` against an in-memory Fake `NXOpen`/`UFSession` across all 16 tools.

### Changed — SolidWorks Remote MCP Parity Upgrade (`solidworks_mcp/`, `:7879`, 15 → 18 Tools)
- **3 New MCP Tools**:
  - `bisect_fillet_radius`: Single-RPC binary search for critical failure radius $R_{\max}$ with automatic feature rollback per probe.
  - `create_chamfer`: Supports `symmetric`, `two_offsets`, and `offset_and_angle` with 5-state diagnostics and `dry_run`/`rollback_on_fail`.
  - `get_tess_triangles`: Extracts lightweight triangulated meshes in mm directly via `IFace2.GetTessTriangles` (immune to Windows lock-screen black screenshots).
- **Unified 5-State Diagnostic Contract**: `create_fillet` and `create_chamfer` now return `OK | WARN_OK | REFUSED | SILENT_NOOP`, `GetWhatsWrong()` details, pre/post geometry & topology `delta`, plus `dry_run` and `rollback_on_fail`.
- **Transport, Queue & Lifecycle Parity**:
  - Upgraded Mac bridge (`server.py`) and Windows worker (`sw_http_worker.py`) to **HTTP/1.1 Keep-Alive** with automatic reconnect retry and proxy bypass.
  - Added queue saturation guard (`MAX_QUEUE_DEPTH=4` → HTTP `503`), live busy/pending metrics on `GET /health`, and Bearer-authenticated `POST /shutdown`.
  - Added isolated `%TEMP%\cad_mcp_stage\sw` staging with unique filenames and automatic TTL/count cleanup.
  - Hardened `start_worker.ps1` to bind strictly to Tailscale IPv4 by default (falling back to `127.0.0.1`), keeping auto-generated gitignored `worker_token.txt`.
  - Added optional Windows-side Pillow PNG compression in `screenshot` (falling back to BMP + macOS `sips`), plus placeholder token protection in `server.py`.

### Added — Tri-Kernel Verification & Multi-Target CLI
- **Concurrent Tri-Kernel Runner (`scripts/tri-kernel-verify.py`)**: Runs the same STEP model and 3D edge coordinates concurrently across SolidWorks (`:7879`), Siemens NX (`:7880`), and optional local FreeCAD/OCCT (`--fc-cmd` / `$FC_CMD_SH`), with local OCCT `isValid()` + `BOPCheck` for the 5th state (`INVALID_RESULT`).
- **Multi-Target Mac Initializer (`scripts/init-mac-client.sh`)**: Added `--target solidworks|nx|all`, `--sw-token`, `--nx-token`, `--sw-port`, and `--nx-port` while remaining fully backwards-compatible with v0.1.0 flags.
- **Docs, Security & Agent-Kit Sync**: Updated `README.md`, `README_EN.md`, `SECURITY.md`, `docs/ARCHITECTURE_AND_SETUP.md`, `docs/MULTI_CLIENT_MCP.md`, `docs/WORKFLOW_MODE.md`, `agent-kit/AGENTS.template.md`, and `agent-kit/skills/cad-obsidian-workflow/SKILL.md` for dual commercial CAD oracles.

---

## [v0.1.0] - 2026-12-11

### Added
- Initial open-source release of **CAD-Agent-Lab** (`a68e73f`):
  - Sanitized `solidworks_mcp/` remote MCP (15 tools, Mac stdlib stdio bridge + Windows STA COM worker + auto-generated `worker_token.txt`).
  - 5-phase F-O-D-I-K workflow SOP, multi-client MCP setup guides, and Tailscale architecture handbook.
  - `obsidian-vault-starter/` (Dataview MOC index, 4 templates, JSON Canvas 1.0 whiteboard sample).
  - `agent-kit/` (`AGENTS.template.md` + `cad-obsidian-workflow` Agent Skill).
  - `scripts/init-mac-client.sh`, `scripts/link-project-to-vault.sh`, and `scripts/scaffold-obsidian-report.py`.
