# CAD-Agent-Lab: Tailscale + SolidWorks / Siemens NX MCP + Obsidian Engineering Workflow

> **A battle-tested, open-source cross-OS AI engineering workflow**:  
> **macOS AI Orchestrator** + **Tailscale Mesh** + **Windows SolidWorks COM & Siemens NX Headless Oracles** + **Obsidian Living Knowledge Vault** + **Codified Agent Skill/Rules**.

[中文文档 (README.md)](./README.md) · [Changelog](./CHANGELOG.md) · [Workflow Mode SOP (CN)](./docs/WORKFLOW_MODE.md) · [Obsidian Output Spec (CN)](./docs/OBSIDIAN_OUTPUT_SPEC.md) · [Architecture & Setup (CN)](./docs/ARCHITECTURE_AND_SETUP.md) · [Multi-Client MCP Config](./docs/MULTI_CLIENT_MCP.md) · [Security Policy](./SECURITY.md)

---

## Why This Workflow?

CAD geometry kernel researchers and mechanical automation engineers frequently hit three structural gaps:

1. **OS Split**: Modern AI coding IDEs and C++/Python toolchains thrive on macOS/Linux, while commercial CAD ground-truth kernels (SolidWorks, Siemens NX / Parasolid) run on Windows workstations.
2. **Ephemeral Experiments**: Benchmarks, screenshots, STEP comparisons, and failure analyses stay buried in chat transcripts and temporary directories instead of compounding into reusable engineering knowledge.
3. **Ad-hoc Prompting**: Without codified agent rules and templates, every new machine or new research milestone requires re-explaining COM/NXOpen gotchas, verification gates, and documentation structure.

**CAD-Agent-Lab** packages the full stack into a zero-bloat, copy-and-run open-source starter kit:

- **`solidworks_mcp/` (`:7879`)**: Zero-dependency macOS stdio MCP bridge (Python stdlib + HTTP/1.1 Keep-Alive + macOS `sips` fallback, automatic local proxy bypass) connecting over Tailscale to a single-threaded Windows COM STA Worker (`sw_http_worker.py`, dynamic `swconst.tlb` enum loading, **18 MCP tools** with unified 5-state diagnostics, single-RPC `bisect_fillet_radius`, `create_chamfer`, lock-screen-safe `get_tess_triangles`, `503` queue guard, `/shutdown`, and Base64 file upload/download).
- **`nx_mcp/` (`:7880`)**: Persistent headless Route B2 Siemens NX daemon (`run_journal.exe`, single license checkout, uses NX's bundled Python with zero extra pip installs) + optional Route B1 GUI mode (`start_gui_bridge.py` via `Alt+F8`) + HTTP/1.1 Keep-Alive stdio bridge, exposing **16 MCP tools** with standardized 5-state diagnostics (`OK`/`WARN_OK`/`REFUSED`/`SILENT_NOOP`), single-RPC in-memory `UndoMark` radius bisection (`bisect_edge_blend_radius`), untrimmed `FaceBlend(no_trim)` sheet-body failure autopsy, `create_chamfer`, `modify_feature`, headless `UFSession.Facet` triangulation, and a dual-worker Tailscale watchdog (`cad_mcp_watchdog.ps1`).
- **5-Phase Closed-Loop Working Mode (`F-O-D-I-K`)**:
  1. **Frame** — Define orthogonal hypotheses, positive test matrix, and explicit guardrail rejection cases.
  2. **Oracle** — Query remote SolidWorks and/or Siemens NX (Parasolid) over Tailscale for atomic reproducible ground-truth geometry and metrics.
  3. **Diff & Render** — Quantify volume/area/topology parity and render unified 2D/3D visuals locally on macOS (immune to Windows lock-screen blank captures).
  4. **Iterate** — Implement/refine local code or CAD models and pass positive + guardrail + full regression gates.
  5. **Distill (Obsidian)** — Write standardized **Design Specs**, **Benchmark Reports**, **Visual Progress Dashboards**, and **JSON Canvas 1.0 Architecture Whiteboards** directly into the project repo's `docs/`, live-synced via symlinks into a clean Obsidian Vault.
- **`obsidian-vault-starter/`**: Minimal Obsidian vault starter (`Baseline` theme + `Dataview` auto-index + 4 Markdown templates + valid `.canvas` whiteboard sample).
- **`agent-kit/`**: Ready-to-install `AGENTS.template.md` and the unified, modular **`cad-geometry-modeling`** hub skill (combining the offline HTML research report design system, the 5-phase SW/NX + Obsidian workflow, **dual-kernel Parasolid white-box probes for Siemens NX and SolidWorks + offline trace analysis scripts**, and a module template for future geometry modeling capabilities), automatically linked via `init-mac-client.sh` / `install-skills.sh`.
- **`solidworks_mcp/pk_probe/`**: Read-only Windows in-process C# `ISwAddin` white-box probe kit for SolidWorks (`PkProbeAddin4.cs` `PK_DEBUG` recorder with `transmit_parts`, `PkProbeAddin6.cs` 22-event `PartDoc` main-thread recorder, `sw_rollback_snapshot.py` feature-level `.x_b`/`.x_t` snapshotter, plus one-command `register_sw_probes.py` / `unregister_sw_probes.py`).

---

## Architecture Overview

```mermaid
flowchart LR
    subgraph Mac["macOS Orchestrator (Any Network)"]
        AI["AI Client (Antigravity / Claude Code / Codex / Cursor / VS Code)"]
        Skill["agent-kit (AGENTS.md + SKILL.md)"]
        SW_MCP["solidworks_mcp/server.py (stdlib stdio, HTTP/1.1 Keep-Alive, sips)"]
        NX_MCP["nx_mcp/server.py (stdlib stdio, HTTP/1.1 Keep-Alive)"]
        Docs["Project Repo docs/ (Specs, Reports, Assets, .canvas)"]
        Obsidian["Obsidian Vault (Symlinked Projects/ + Dataview Index)"]

        Skill -.-> AI
        AI <-->|"MCP stdio"| SW_MCP
        AI <-->|"MCP stdio"| NX_MCP
        AI --> Docs
        Docs -.->|"ln -s live sync"| Obsidian
    end

    SW_MCP <==>|"Tailscale WireGuard (:7879)"| SW_Worker
    NX_MCP <==>|"Tailscale WireGuard (:7880)"| NX_Worker

    subgraph Win["Windows Compute / Dual-Oracle Host"]
        FW["Windows Firewall (Allow 100.64.0.0/10 -> TCP 7879 & 7880)"]
        SW_Worker["sw_http_worker.py (Bearer Auth + Single-Thread STA COM)"]
        SW["SolidWorks (Parasolid Interactive Session)"]
        NX_Worker["nx_http_worker.py (Bearer Auth + Main-Thread Queue · B2 Headless / B1 GUI)"]
        NX["Siemens NX (Parasolid V39 Engine)"]

        FW --> SW_Worker <-->|"pywin32 COM"| SW
        FW --> NX_Worker <-->|"NXOpen / UFSession"| NX
    end
```

---

## 10-Minute Quick Start

### 1. Start the Windows SolidWorks and/or Siemens NX Worker

Ensure Tailscale is running on Windows, then set up either or both workers:

**Option A — SolidWorks Worker (`:7879`)**: copy `solidworks_mcp/windows_agent/` to Windows (e.g., `C:\sw_mcp\windows_agent\`), install `pywin32` on **64-bit Python 3.10+**, allow TCP `7879` from Tailscale (`100.64.0.0/10`), open SolidWorks, and run `.\start_worker.ps1`:

```powershell
cd C:\sw_mcp\windows_agent
pip install -r requirements.txt
New-NetFirewallRule -DisplayName "SolidWorks MCP Worker (Tailscale)" `
  -Direction Inbound -Protocol TCP -LocalPort 7879 -RemoteAddress 100.64.0.0/10 -Action Allow
.\start_worker.ps1
```

**Option B — Siemens NX Worker (`:7880`, Headless B2)**: copy `nx_mcp/windows_agent/` to Windows (e.g., `C:\nx_mcp\windows_agent\`). **No external pip packages are required** (reuses NX's bundled Python runtime). Allow TCP `7880` from Tailscale (`100.64.0.0/10`) and run `.\start_worker.ps1`:

```powershell
New-NetFirewallRule -DisplayName "NX MCP Worker (Tailscale)" `
  -Direction Inbound -Protocol TCP -LocalPort 7880 -RemoteAddress 100.64.0.0/10 -Action Allow
cd C:\nx_mcp\windows_agent
.\start_worker.ps1
```

On first run, each `start_worker.ps1` automatically generates a random 32-hex Bearer token into gitignored `worker_token.txt` and prints your Windows Tailscale IPv4 and token. Optionally run `nx_mcp/windows_agent/install_autostart.ps1` for a user-level auto-start watchdog monitoring both `:7879` and `:7880` (see [nx_mcp/README.md](./nx_mcp/README.md)).

### 2. Clone & Initialize Your Mac Client

Connect your Mac to the same Tailnet (or accept a Tailscale **Node Share** of the Windows host), then clone and run:

```bash
git clone https://github.com/liyongzheng666/cad-agent-lab.git
cd cad-agent-lab

# SolidWorks only (default)
./scripts/init-mac-client.sh --ip <WIN_TAILSCALE_IP> --token <SW_TOKEN>

# Siemens NX only
./scripts/init-mac-client.sh --target nx --ip <WIN_TAILSCALE_IP> --token <NX_TOKEN>

# Both SolidWorks + Siemens NX
./scripts/init-mac-client.sh --target all --ip <WIN_TAILSCALE_IP> --sw-token <SW_TOKEN> --nx-token <NX_TOKEN>
```

This script verifies prerequisites, fixes executable permissions, creates local `config.json` (mode `600`), runs the offline stdio mock tests (`test_mcp.py`), probes `/health` with `--noproxy '*'`, **symlinks the unified `cad-geometry-modeling` skill**, and outputs ready-to-paste MCP configs for Antigravity, Claude Code, Codex, VS Code, Cursor, Gemini CLI, and OpenCode. Use `./scripts/init-mac-client.sh --skills-only` or `./scripts/install-skills.sh --clean-legacy` to install/sync the skill standalone.

### 3. Link Your Project Docs to Obsidian & Scaffold a Milestone

```bash
# Mount a project's docs/ folder into your Obsidian Vault via symlink (zero duplication)
./scripts/link-project-to-vault.sh /path/to/my-project/docs ~/Obsidian/MyVault my-project

# Scaffold a new topic with Design Spec + Benchmark Report + JSON Canvas Whiteboard + assets/
python3 scripts/scaffold-obsidian-report.py \
  --project-docs /path/to/my-project/docs \
  --vault-project-name my-project \
  --slug fillet-study-v1 \
  --title "Fillet Overflow Study V1"
```

### 4. Codify the Workflow into Your AI Agent

Copy `agent-kit/AGENTS.template.md` into your repository root as `AGENTS.md`, and run `./scripts/install-skills.sh --clean-legacy` (also invoked automatically by `init-mac-client.sh`) to symlink the unified `cad-geometry-modeling` hub skill into `~/.agents/skills/` and `~/.gemini/config/skills/` (see [agent-kit/README.md](./agent-kit/README.md)). Future geometry modeling modules added to this repo take effect automatically on `git pull`.

---

## Security & License

- **Read [SECURITY.md](./SECURITY.md) before deploying**: `run_python` executes code inside the Windows worker process, so treat your Bearer token as remote execution credentials, never commit `config.json` or `worker_token.txt`, and use Tailscale **Node Sharing** when collaborating across accounts.
- Licensed under the [MIT License](./LICENSE).
