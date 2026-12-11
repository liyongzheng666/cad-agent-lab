# CAD-Agent-Lab: Tailscale + SolidWorks MCP + Obsidian Engineering Workflow

> **A battle-tested, open-source cross-OS AI engineering workflow**:  
> **macOS AI Orchestrator** + **Tailscale Mesh** + **Windows SolidWorks COM Oracle** + **Obsidian Living Knowledge Vault** + **Codified Agent Skill/Rules**.

[中文文档 (README.md)](./README.md) · [Workflow Mode SOP (CN)](./docs/WORKFLOW_MODE.md) · [Obsidian Output Spec (CN)](./docs/OBSIDIAN_OUTPUT_SPEC.md) · [Architecture & Setup (CN)](./docs/ARCHITECTURE_AND_SETUP.md) · [Multi-Client MCP Config](./docs/MULTI_CLIENT_MCP.md) · [Security Policy](./SECURITY.md)

---

## Why This Workflow?

CAD geometry kernel researchers and mechanical automation engineers frequently hit three structural gaps:

1. **OS Split**: Modern AI coding IDEs and C++/Python toolchains thrive on macOS/Linux, while commercial CAD ground-truth kernels (SolidWorks / Parasolid) require an interactive Windows desktop session.
2. **Ephemeral Experiments**: Benchmarks, screenshots, STEP comparisons, and failure analyses stay buried in chat transcripts and temporary directories instead of compounding into reusable engineering knowledge.
3. **Ad-hoc Prompting**: Without codified agent rules and templates, every new machine or new research milestone requires re-explaining COM gotchas, verification gates, and documentation structure.

**CAD-Agent-Lab** packages the full stack into a zero-bloat, copy-and-run open-source starter kit:

- **`solidworks_mcp/`**: Zero-dependency macOS stdio MCP bridge (Python stdlib + macOS `sips` BMP→PNG conversion, automatic local proxy bypass) connecting over Tailscale to a single-threaded Windows COM STA Worker (`sw_http_worker.py`, dynamic `swconst.tlb` enum loading, 15 MCP tools, Base64 file upload/download).
- **5-Phase Closed-Loop Working Mode (`F-O-D-I-K`)**:
  1. **Frame** — Define orthogonal hypotheses, positive test matrix, and explicit guardrail rejection cases.
  2. **Oracle** — Query remote SolidWorks (Parasolid) over Tailscale for atomic reproducible ground-truth geometry and metrics.
  3. **Diff & Render** — Quantify volume/area/topology parity and render unified 2D/3D visuals locally on macOS (immune to Windows lock-screen blank captures).
  4. **Iterate** — Implement/refine local code or CAD models and pass positive + guardrail + full regression gates.
  5. **Distill (Obsidian)** — Write standardized **Design Specs**, **Benchmark Reports**, **Visual Progress Dashboards**, and **JSON Canvas 1.0 Architecture Whiteboards** directly into the project repo's `docs/`, live-synced via symlinks into a clean Obsidian Vault.
- **`obsidian-vault-starter/`**: Minimal Obsidian vault starter (`Baseline` theme + `Dataview` auto-index + 4 Markdown templates + valid `.canvas` whiteboard sample).
- **`agent-kit/`**: Ready-to-install `AGENTS.template.md` and `cad-obsidian-workflow` Agent Skill so AI assistants permanently follow the workflow across machines and sessions.

---

## Architecture Overview

```mermaid
flowchart LR
    subgraph Mac["macOS Orchestrator (Any Network)"]
        AI["AI Client (Antigravity / Claude Code / Codex / Cursor / VS Code)"]
        Skill["agent-kit (AGENTS.md + SKILL.md)"]
        MCP["solidworks_mcp/server.py (stdlib stdio, ProxyHandler({}), sips)"]
        Docs["Project Repo docs/ (Specs, Reports, Assets, .canvas)"]
        Obsidian["Obsidian Vault (Symlinked Projects/ + Dataview Index)"]

        Skill -.-> AI
        AI <-->|"MCP stdio"| MCP
        AI --> Docs
        Docs -.->|"ln -s live sync"| Obsidian
    end

    MCP <==>|"Tailscale WireGuard (100.64.0.0/10)"| Worker

    subgraph Win["Windows Compute / Oracle Host"]
        FW["Windows Firewall (Allow 100.64.0.0/10 -> TCP 7879)"]
        Worker["sw_http_worker.py (Bearer Auth + Single-Thread STA COM)"]
        SW["SolidWorks (Parasolid Interactive Session)"]

        FW --> Worker <-->|"pywin32 COM"| SW
    end
```

---

## 10-Minute Quick Start

### 1. Start the Windows SolidWorks Worker

Copy `solidworks_mcp/windows_agent/` to your Windows machine (e.g., `C:\sw_mcp\windows_agent\`), ensure Tailscale is running, and install `pywin32` on **64-bit Python 3.10+**:

```powershell
cd C:\sw_mcp\windows_agent
pip install -r requirements.txt
```

Allow TCP `7879` **only from the Tailscale CGNAT range (`100.64.0.0/10`)** in an Administrator PowerShell:

```powershell
New-NetFirewallRule -DisplayName "SolidWorks MCP Worker (Tailscale)" `
  -Direction Inbound -Protocol TCP -LocalPort 7879 -RemoteAddress 100.64.0.0/10 -Action Allow
```

Open SolidWorks (matching the privilege level of your terminal), then run:

```powershell
.\start_worker.ps1
```

On first run, `start_worker.ps1` automatically generates a random 32-hex Bearer token into gitignored `worker_token.txt` and prints your Windows Tailscale IPv4 and token.

### 2. Clone & Initialize Your Mac Client

Connect your Mac to the same Tailnet (or accept a Tailscale **Node Share** of the Windows host), then clone and run:

```bash
git clone https://github.com/liyongzheng666/cad-agent-lab.git
cd cad-agent-lab
./scripts/init-mac-client.sh --ip <WIN_TAILSCALE_IP> --token <TOKEN_FROM_WINDOWS>
```

This script verifies Python & `sips`, fixes executable permissions, creates local `solidworks_mcp/config.json`, runs the offline stdio mock test (`test_mcp.py`), probes `/health` with `--noproxy '*'`, and outputs ready-to-paste MCP configs for Antigravity, Claude Code, Codex, VS Code, Cursor, Gemini CLI, and OpenCode.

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

Copy `agent-kit/AGENTS.template.md` into your repository root as `AGENTS.md`, and install `agent-kit/skills/cad-obsidian-workflow` into your AI client's skills directory (see [agent-kit/README.md](./agent-kit/README.md)).

---

## Security & License

- **Read [SECURITY.md](./SECURITY.md) before deploying**: `run_python` executes code inside the Windows worker process, so treat your Bearer token as remote execution credentials, never commit `config.json` or `worker_token.txt`, and use Tailscale **Node Sharing** when collaborating across accounts.
- Licensed under the [MIT License](./LICENSE).
