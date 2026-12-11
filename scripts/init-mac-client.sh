#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
SW_DIR="$REPO_ROOT/solidworks_mcp"
CONFIG_FILE="$SW_DIR/config.json"

WIN_IP=""
TOKEN=""
PORT="7879"
TIMEOUT_S="60"
SKIP_NETWORK=0

usage() {
  cat <<EOF
Usage: $(basename "$0") [options]

Initialize the macOS SolidWorks MCP client in this repository.

Options:
  --ip <WIN_TAILSCALE_IP>   Windows Tailscale IPv4 (e.g. 100.x.y.z)
  --token <BEARER_TOKEN>    Shared token printed by Windows start_worker.ps1
  --port <PORT>             Windows worker port (default: 7879)
  --timeout <SECONDS>       Default RPC timeout in seconds (default: 60)
  --skip-network            Skip live curl /health probe (offline setup)
  -h, --help                Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --ip) WIN_IP="${2:-}"; shift 2 ;;
    --token) TOKEN="${2:-}"; shift 2 ;;
    --port) PORT="${2:-}"; shift 2 ;;
    --timeout) TIMEOUT_S="${2:-}"; shift 2 ;;
    --skip-network) SKIP_NETWORK=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

echo "==> [1/5] Checking macOS prerequisites (python3, sips, tailscale)..."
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
echo "    python3 : $PYTHON_BIN ($("$PYTHON_BIN" --version 2>&1))"

if command -v sips >/dev/null 2>&1; then
  echo "    sips    : $(command -v sips)"
else
  echo "    WARNING : sips not found (screenshot BMP->PNG requires macOS /usr/bin/sips)"
fi

if command -v tailscale >/dev/null 2>&1; then
  echo "    tailscale: $(command -v tailscale)"
elif [[ -x "/Applications/Tailscale.app/Contents/MacOS/Tailscale" ]]; then
  echo "    tailscale: /Applications/Tailscale.app/Contents/MacOS/Tailscale"
else
  echo "    WARNING : Tailscale CLI not detected. Ensure Tailscale for macOS is installed and logged in."
fi

echo "==> [2/5] Fixing executable permissions and clearing quarantine attributes..."
chmod +x "$SW_DIR/run.sh" "$SW_DIR/test_mcp.py"
if command -v xattr >/dev/null 2>&1; then
  xattr -dr com.apple.quarantine "$SW_DIR" 2>/dev/null || true
fi

echo "==> [3/5] Writing local solidworks_mcp/config.json (gitignored)..."
if [[ -z "$WIN_IP" || -z "$TOKEN" ]]; then
  if [[ -f "$CONFIG_FILE" ]]; then
    echo "    Keeping existing $CONFIG_FILE (pass --ip and --token to overwrite)."
  else
    cp "$SW_DIR/config.example.json" "$CONFIG_FILE"
    chmod 600 "$CONFIG_FILE"
    echo "    Created placeholder $CONFIG_FILE from config.example.json."
    echo "    Edit it with your Windows Tailscale IP and token, or re-run with --ip and --token."
  fi
else
  "$PYTHON_BIN" - "$CONFIG_FILE" "$WIN_IP" "$PORT" "$TOKEN" "$TIMEOUT_S" <<'PY'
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
  chmod 600 "$CONFIG_FILE"
  echo "    Wrote $CONFIG_FILE (mode 600)."
fi

echo "==> [4/5] Running offline stdio MCP self-test (test_mcp.py)..."
"$PYTHON_BIN" "$SW_DIR/test_mcp.py"

if [[ "$SKIP_NETWORK" -eq 0 && -n "$WIN_IP" ]]; then
  echo "==> [5/5] Probing Windows worker health (bypassing local proxy)..."
  if curl --noproxy '*' -fsS --max-time 5 "http://${WIN_IP}:${PORT}/health"; then
    echo ""
    echo "    [OK] Remote SolidWorks worker is reachable over Tailscale!"
  else
    echo ""
    echo "    [WARN] Could not reach http://${WIN_IP}:${PORT}/health."
    echo "    Check: Tailscale status, Windows firewall (100.64.0.0/10 -> ${PORT}), start_worker.ps1, and proxy TUN exclusions."
  fi
else
  echo "==> [5/5] Skipped live network probe."
fi

RUN_SH_ABS="$(cd "$SW_DIR" && pwd)/run.sh"
cat <<EOF

====================================================================
Ready! Paste the following MCP entry into your AI client config:
====================================================================

[Antigravity: ~/.gemini/config/mcp_config.json]
[Gemini CLI : ~/.gemini/settings.json]
[Cursor     : ~/.cursor/mcp.json]
{
  "mcpServers": {
    "solidworks": {
      "command": "${RUN_SH_ABS}",
      "args": []
    }
  }
}

[Claude Code CLI]
claude mcp add solidworks -- "${RUN_SH_ABS}"

[Codex: ~/.codex/config.toml]
[mcp_servers.solidworks]
command = "${RUN_SH_ABS}"
args = []

See docs/MULTI_CLIENT_MCP.md for VS Code / OpenCode / Claude Desktop.
EOF
