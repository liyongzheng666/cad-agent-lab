#!/usr/bin/env bash
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONUNBUFFERED=1

# Resolve python3 reliably even when launched from macOS GUI apps with minimal PATH
if [[ -n "${SW_MCP_PYTHON:-}" ]] && [[ -x "${SW_MCP_PYTHON}" ]]; then
  PYTHON_BIN="${SW_MCP_PYTHON}"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="$(command -v python3)"
elif [[ -x "/opt/homebrew/bin/python3" ]]; then
  PYTHON_BIN="/opt/homebrew/bin/python3"
elif [[ -x "/usr/local/bin/python3" ]]; then
  PYTHON_BIN="/usr/local/bin/python3"
elif [[ -x "/usr/bin/python3" ]]; then
  PYTHON_BIN="/usr/bin/python3"
else
  echo "Error: python3 not found. Install Python 3.10+ or set SW_MCP_PYTHON." >&2
  exit 1
fi

exec "$PYTHON_BIN" "$HERE/server.py"
