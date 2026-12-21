---
name: cad-obsidian-workflow
description: "[Legacy alias — unified into cad-geometry-modeling] Execute the codified 5-phase closed-loop CAD engineering workflow (Frame -> SolidWorks / Siemens NX Tailscale Oracle -> Diff & Render -> Iterate -> Obsidian Living Vault Distillation)."
---

> **Unified Skill Notice**: This workflow has been merged into the unified geometric modeling hub skill at [`../cad-geometry-modeling/SKILL.md`](../cad-geometry-modeling/SKILL.md) (see [`modules/02-cross-kernel-obsidian-workflow.md`](../cad-geometry-modeling/modules/02-cross-kernel-obsidian-workflow.md)). Run `./scripts/install-skills.sh --clean-legacy` to migrate your local symlink to `cad-geometry-modeling`.

# CAD-Agent-Lab 5-Phase Workflow & Obsidian Distillation Skill

Follow this codified working mode whenever conducting cross-OS CAD verification (macOS AI + Tailscale + Windows SolidWorks MCP) and distilling results into Obsidian.

## Phase 1 — Frame (Hypotheses, Matrix & Guardrails)

1. State the exact geometric/engineering problem, boundary conditions, and candidate hypotheses (`H1`, `H2`, ...).
2. Design an explicit test matrix (e.g., `cases.json`) containing BOTH:
   - **Positive cases**: representative nominal and boundary configurations expected to succeed.
   - **Guardrail (negative) cases**: degenerate, self-intersecting, or out-of-spec configurations that MUST be cleanly refused (never silently produce invalid topology).
3. Define objective pass/fail metrics upfront (`ΔVol` in `mm³`, `ΔArea` in `mm²`, face/edge counts `F/E`, `BOPCheck`).

## Phase 2 — Oracle (Remote SolidWorks / Siemens NX over Tailscale)

1. Probe connectivity first using `solidworks.version` / `nx.version` and `list_documents`.
   - If terminal debugging is required on macOS, always pass `curl --noproxy '*' http://<WIN_TS_IP>:7879/health` (SolidWorks) or `:7880/health` (Siemens NX) because system HTTP proxies rarely bypass `100.64.0.0/10`.
2. Respect the single-threaded main/STA workers:
   - Execute each benchmark case atomically and always clean up in `finally:` (`solidworks.close_document(save=False)` or `nx.close_document(close_all=True)`).
   - On Siemens NX, leverage `undo_mark`, `dry_run=true`, and single-RPC `bisect_edge_blend_radius` for fast in-memory sweeps, and use `create_face_blend(trim_option="no_trim")` + `export_file(include_sheets=true)` to separate surface-solver vs. trimming/capping failures.
   - For batches (>5 cases), append results per case to a `.jsonl` file and support `--resume`.
   - When uploading local files via `open_file(local_path=...)`, use unique filenames to avoid collisions when multiple Macs share one Windows host.
3. Follow the engine-specific rules inside `run_python`:
   - **SolidWorks (`solidworks.run_python`)**:
     - Call zero-arg COM methods/properties via `helpers["get0"](obj, "AttrName")` to avoid `pywin32` late-binding callable errors.
     - Pass `ByRef` out-parameters using `helpers["byref_i4"](0)` and read via `helpers["byref_val"](ref)`.
     - Never hardcode English plane names (`Front Plane`); fall back to 1-based `RefPlane` feature order (1=Front, 2=Top, 3=Right) for localized SolidWorks UIs.
     - Convert units explicitly (`helpers["mm_to_m"]` / `helpers["m_to_mm"]`, radians vs degrees) when calling raw COM APIs.
   - **Siemens NX (`nx.run_python`)**:
     - Always call `session.UpdateManager.DoUpdate(mark)` after modifying features/expressions and verify volume/face deltas before trusting metrics.
     - Always call `builder.Destroy()` in `finally:` blocks to avoid leaking handles in the persistent headless daemon.

## Phase 3 — Diff & Render (Quantitative Parity & Unified Visuals)

1. Compute objective parity metrics (`MATCH`, `DIFF`, `BOTH-REFUSED`, `LOCAL-RESCUED`) between local engine outputs and SolidWorks ground truth.
2. Prefer exporting STEP (`export_file(format="step", local_path=...)`) back to macOS and rendering unified camera-matched 2D/3D comparison plates locally instead of relying on Windows `screenshot` (which can produce blank frames when Windows is locked).
3. Save final figures cleanly under `docs/assets/<topic-slug>/` with semantic filenames (`fig1_<module>_math_2d.png`, `fig2_<module>_solved_3d.png`).

## Phase 4 — Iterate (Implementation & Regression Gate)

1. Implement or refine local code/models with explicit guardrail checks.
2. Do not declare victory until all three pass simultaneously:
   - Positive milestone cases
   - Negative guardrail refusal cases (100% clean rejection)
   - Full historical regression suite (`0 FAILED`)

## Phase 5 — Distill (Obsidian 4-Artifact Output)

Never leave milestone findings trapped in chat history or temporary directories. Write back into the project repository's `docs/` folder (symlinked into the Obsidian Vault's `Projects/<vault-project-name>/`):

1. **Design / Method Spec** (`docs/YYYY-MM-DD-<slug>-design.md`):
   - YAML frontmatter (`title`, `project`, `type: design-spec`, `status`, `milestone`, `created`, `updated`, `tags`).
   - Obsidian Callouts (`> [!NOTE]`, `> [!TIP]`, `> [!IMPORTANT]`, `> [!WARNING]`), KaTeX equations with explicit units, guardrail table, and relative image links `![caption](assets/<slug>/fig.png)`.
2. **Benchmark Parity Report** (`docs/YYYY-MM-DD-<slug>-benchmark.md` or `benchmark-report.md`):
   - Group overview table, hypothesis elimination table with first counterexamples, and per-case parity table (`ΔVol`, `F/E`, status).
3. **Visual Progress Dashboard** (`docs/visual-progress-report.md`):
   - Top milestone Kanban table + per-milestone showcase figures and concise quantitative bullets.
4. **JSON Canvas 1.0 Whiteboard** (`docs/YYYY-MM-DD-<slug>-whiteboard.canvas`):
   - Top summary banner (`color: "5"`) + grouped left-to-right sections (`1`=pain, `2`=guardrails, `3`=oracle/diff, `4`=solution, `5`=summary) connected by labeled `edges`.
   - Maintain `>= 40px` inner padding and card gaps, `>= 120px` corridors between groups, zero overlapping bounding boxes.
   - **CRITICAL**: All Canvas `file` node paths MUST be **Vault-root relative** (e.g., `Projects/<vault-project-name>/assets/<slug>/fig1.png`), NOT relative to the `.canvas` file!
   - Always validate generated `.canvas` files with `json.loads()` and verify zero overlap before finishing.

## Security Hygiene

- Never write real Tailscale IPs, personal emails, or Bearer tokens into tracked documentation or source files.
- Keep `solidworks_mcp/config.json`, `nx_mcp/config.json`, and `worker_token.txt` gitignored at all times.
