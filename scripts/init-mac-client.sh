#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
SW_DIR="$REPO_ROOT/solidworks_mcp"
NX_DIR="$REPO_ROOT/nx_mcp"

TARGET="solidworks"
WIN_IP=""
TOKEN=""
SW_TOKEN=""
NX_TOKEN=""
PORT=""
SW_PORT="7879"
NX_PORT="7880"
TIMEOUT_S="60"
SKIP_NETWORK=0
INSTALL_SKILLS=1
SKILLS_ONLY=0
SKILL_MODE="symlink"
CLEAN_LEGACY_SKILLS=0

usage() {
  cat <<EOF
Usage: $(basename "$0") [options]

Initialize macOS remote CAD MCP client(s) and install the unified geometric
modeling skill (cad-geometry-modeling) in one workflow.

Options:
  --target <solidworks|nx|all>  Which MCP client to initialize (default: solidworks)
  --ip <WIN_TAILSCALE_IP>       Windows Tailscale IPv4 (e.g. 100.x.y.z)
  --token <BEARER_TOKEN>        Shared token for selected target (or both if --target all)
  --sw-token <BEARER_TOKEN>     Token specifically for SolidWorks worker (overrides --token)
  --nx-token <BEARER_TOKEN>     Token specifically for Siemens NX worker (overrides --token)
  --port <PORT>                 Worker port for single target (default: 7879 for SW, 7880 for NX)
  --sw-port <PORT>              SolidWorks worker port (default: 7879)
  --nx-port <PORT>              Siemens NX worker port (default: 7880)
  --timeout <SECONDS>           Default RPC timeout in seconds (default: 60)
  --skip-network                Skip live curl /health probe (offline setup)
  --skills-only                 Install/sync the unified Skill only (skip MCP setup)
  --skip-skills                 Skip unified Skill installation (MCP setup only)
  --skill-mode <symlink|copy>   Skill install mode (default: symlink, auto-updates on git pull)
  --clean-legacy-skills         Remove legacy 'cad-obsidian-workflow' symlinks after installing
  -h, --help                    Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --target) TARGET="${2:-}"; shift 2 ;;
    --ip) WIN_IP="${2:-}"; shift 2 ;;
    --token) TOKEN="${2:-}"; shift 2 ;;
    --sw-token) SW_TOKEN="${2:-}"; shift 2 ;;
    --nx-token) NX_TOKEN="${2:-}"; shift 2 ;;
    --port) PORT="${2:-}"; shift 2 ;;
    --sw-port) SW_PORT="${2:-}"; shift 2 ;;
    --nx-port) NX_PORT="${2:-}"; shift 2 ;;
    --timeout) TIMEOUT_S="${2:-}"; shift 2 ;;
    --skip-network) SKIP_NETWORK=1; shift ;;
    --skills-only) SKILLS_ONLY=1; shift ;;
    --skip-skills) INSTALL_SKILLS=0; shift ;;
    --skill-mode) SKILL_MODE="${2:-}"; shift 2 ;;
    --clean-legacy-skills) CLEAN_LEGACY_SKILLS=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

run_skill_install() {
  local extra_flags=(--mode "$SKILL_MODE")
  if [[ "$CLEAN_LEGACY_SKILLS" -eq 1 ]]; then
    extra_flags+=(--clean-legacy)
  fi
  chmod +x "$SCRIPT_DIR/install-skills.sh"
  "$SCRIPT_DIR/install-skills.sh" "${extra_flags[@]}"
}

if [[ "$SKILLS_ONLY" -eq 1 ]]; then
  run_skill_install
  exit 0
fi

case "$TARGET" in
  solidworks|nx|all) ;;
  *) echo "ERROR: --target must be one of: solidworks, nx, all (got '$TARGET')" >&2; exit 1 ;;
esac

if [[ -n "$PORT" ]]; then
  if [[ "$TARGET" == "solidworks" ]]; then
    SW_PORT="$PORT"
  elif [[ "$TARGET" == "nx" ]]; then
    NX_PORT="$PORT"
  fi
fi

[[ -z "$SW_TOKEN" ]] && SW_TOKEN="$TOKEN"
[[ -z "$NX_TOKEN" ]] && NX_TOKEN="$TOKEN"

ENABLE_SW=0
ENABLE_NX=0
[[ "$TARGET" == "solidworks" || "$TARGET" == "all" ]] && ENABLE_SW=1
[[ "$TARGET" == "nx" || "$TARGET" == "all" ]] && ENABLE_NX=1

echo "==> [1/6] Checking macOS prerequisites (python3, sips, tailscale)..."
if command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="$(command -v python3)"
elif [[ -x "/opt/homebrew/bin/python3" ]]; then
  PYTHON_BIN="/opt/homebrew/bin/python3"
elif [[ -x "/usr/local/bin/python3" ]]; then
  PYTHON_BIN="/usr/local/bin/python3"
else
  echo "ERROR: python3 not found. Please install Python 3.10+ first." >&2
  exit 1
fi
echo "    python3  : $PYTHON_BIN ($("$PYTHON_BIN" --version 2>&1))"

if [[ "$ENABLE_SW" -eq 1 ]]; then
  if command -v sips >/dev/null 2>&1; then
    echo "    sips     : $(command -v sips)"
  else
    echo "    WARNING  : sips not found (SolidWorks screenshot BMP->PNG requires macOS /usr/bin/sips)"
  fi
fi

if command -v tailscale >/dev/null 2>&1; then
  echo "    tailscale: $(command -v tailscale)"
elif [[ -x "/Applications/Tailscale.app/Contents/MacOS/Tailscale" ]]; then
  echo "    tailscale: /Applications/Tailscale.app/Contents/MacOS/Tailscale"
else
  echo "    WARNING  : Tailscale CLI not detected. Ensure Tailscale for macOS is installed and logged in."
fi

write_config() {
  local dir="$1"
  local label="$2"
  local port="$3"
  local tok="$4"
  local cfg="$dir/config.json"

  if [[ -z "$WIN_IP" || -z "$tok" ]]; then
    if [[ -f "$cfg" ]]; then
      echo "    [$label] Keeping existing $cfg (pass --ip and token to overwrite)."
    else
      cp "$dir/config.example.json" "$cfg"
      chmod 600 "$cfg"
      echo "    [$label] Created placeholder $cfg from config.example.json."
      echo "    [$label] Edit it with your Windows Tailscale IP and token, or re-run with --ip and token."
    fi
  else
    "$PYTHON_BIN" - "$cfg" "$WIN_IP" "$port" "$tok" "$TIMEOUT_S" <<'PY'
import json, sys
path, ip, port, token, timeout_s = sys.argv[1:]
cfg = {
    "base_url": f"http://{ip}:{port}",
    "token": token,
    "timeout_s": int(timeout_s),
}
with open(path, "w", encoding="utf-8") as fh:
    json.dump(cfg, fh, indent=2)
    fh.write("\n")
PY
    chmod 600 "$cfg"
    echo "    [$label] Wrote $cfg (mode 600)."
  fi
}

probe_health() {
  local label="$1"
  local port="$2"
  if curl --noproxy '*' -fsS --max-time 5 "http://${WIN_IP}:${port}/health"; then
    echo ""
    echo "    [OK] Remote ${label} worker is reachable over Tailscale!"
  else
    echo ""
    echo "    [WARN] Could not reach http://${WIN_IP}:${port}/health (${label})."
    echo "    Check: Tailscale status, Windows firewall (100.64.0.0/10 -> ${port}), start_worker.ps1, and proxy TUN exclusions."
  fi
}

echo "==> [2/6] Fixing executable permissions and clearing quarantine attributes..."
if [[ "$ENABLE_SW" -eq 1 ]]; then
  chmod +x "$SW_DIR/run.sh" "$SW_DIR/test_mcp.py"
  command -v xattr >/dev/null 2>&1 && xattr -dr com.apple.quarantine "$SW_DIR" 2>/dev/null || true
fi
if [[ "$ENABLE_NX" -eq 1 ]]; then
  chmod +x "$NX_DIR/run.sh" "$NX_DIR/test_mcp.py"
  command -v xattr >/dev/null 2>&1 && xattr -dr com.apple.quarantine "$NX_DIR" 2>/dev/null || true
fi

echo "==> [3/6] Writing local config.json file(s) (gitignored)..."
[[ "$ENABLE_SW" -eq 1 ]] && write_config "$SW_DIR" "solidworks" "$SW_PORT" "$SW_TOKEN"
[[ "$ENABLE_NX" -eq 1 ]] && write_config "$NX_DIR" "nx" "$NX_PORT" "$NX_TOKEN"

echo "==> [4/6] Running offline stdio MCP self-test(s)..."
[[ "$ENABLE_SW" -eq 1 ]] && "$PYTHON_BIN" "$SW_DIR/test_mcp.py"
[[ "$ENABLE_NX" -eq 1 ]] && "$PYTHON_BIN" "$NX_DIR/test_mcp.py"

if [[ "$SKIP_NETWORK" -eq 0 && -n "$WIN_IP" ]]; then
  echo "==> [5/6] Probing Windows worker health (bypassing local proxy)..."
  [[ "$ENABLE_SW" -eq 1 ]] && probe_health "SolidWorks" "$SW_PORT"
  [[ "$ENABLE_NX" -eq 1 ]] && probe_health "Siemens NX" "$NX_PORT"
else
  echo "==> [5/6] Skipped live network probe."
fi

if [[ "$INSTALL_SKILLS" -eq 1 ]]; then
  echo "==> [6/6] Installing unified CAD Geometry Modeling Skill..."
  run_skill_install
else
  echo "==> [6/6] Skipped unified Skill installation (--skip-skills)."
fi

SW_RUN_SH="$(cd "$SW_DIR" && pwd)/run.sh"
NX_RUN_SH="$(cd "$NX_DIR" && pwd)/run.sh"

echo ""
echo "===================================================================="
echo "Ready! Paste the following MCP entry into your AI client config:"
echo "===================================================================="
echo ""
echo "[Antigravity: ~/.gemini/config/mcp_config.json]"
echo "[Gemini CLI : ~/.gemini/settings.json]"
echo "[Cursor     : ~/.cursor/mcp.json]"
echo "{"
echo "  \"mcpServers\": {"
if [[ "$ENABLE_SW" -eq 1 && "$ENABLE_NX" -eq 1 ]]; then
  cat <<EOF
    "solidworks": {
      "command": "${SW_RUN_SH}",
      "args": []
    },
    "nx": {
      "command": "${NX_RUN_SH}",
      "args": []
    }
EOF
elif [[ "$ENABLE_SW" -eq 1 ]]; then
  cat <<EOF
    "solidworks": {
      "command": "${SW_RUN_SH}",
      "args": []
    }
EOF
else
  cat <<EOF
    "nx": {
      "command": "${NX_RUN_SH}",
      "args": []
    }
EOF
fi
echo "  }"
echo "}"
echo ""
echo "[Claude Code CLI]"
[[ "$ENABLE_SW" -eq 1 ]] && echo "claude mcp add solidworks -- \"${SW_RUN_SH}\""
[[ "$ENABLE_NX" -eq 1 ]] && echo "claude mcp add nx -- \"${NX_RUN_SH}\""
echo ""
echo "[Codex: ~/.codex/config.toml]"
if [[ "$ENABLE_SW" -eq 1 ]]; then
  cat <<EOF
[mcp_servers.solidworks]
command = "${SW_RUN_SH}"
args = []
EOF
fi
if [[ "$ENABLE_NX" -eq 1 ]]; then
  cat <<EOF
[mcp_servers.nx]
command = "${NX_RUN_SH}"
args = []
EOF
fi
echo ""
echo "See docs/MULTI_CLIENT_MCP.md for VS Code / OpenCode / Claude Desktop."
