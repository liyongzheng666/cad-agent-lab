#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
SKILL_NAME="cad-geometry-modeling"
SKILL_SRC="$REPO_ROOT/agent-kit/skills/$SKILL_NAME"
LEGACY_SKILL_NAME="cad-obsidian-workflow"

MODE="symlink"
CLIENTS="all"
CLEAN_LEGACY=0
UNINSTALL=0
VERIFY_ONLY=0

usage() {
  cat <<EOF
Usage: $(basename "$0") [options]

Install or update the unified geometric modeling skill ($SKILL_NAME)
from this cad-agent-lab repository into local AI client skill directories.

Options:
  --mode <symlink|copy>              Install via symlink (default, auto-updates on git pull)
                                     or standalone copy (for air-gapped environments)
  --clients <all|antigravity|agents> Target skill directories (default: all -> both
                                     ~/.agents/skills and ~/.gemini/config/skills)
  --clean-legacy                     Remove legacy '$LEGACY_SKILL_NAME' symlinks
                                     (now unified inside '$SKILL_NAME')
  --uninstall                        Remove installed '$SKILL_NAME' links/copies
  --verify-only                      Verify skill bundle structure and scripts only
  -h, --help                         Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode) MODE="${2:-}"; shift 2 ;;
    --clients) CLIENTS="${2:-}"; shift 2 ;;
    --clean-legacy) CLEAN_LEGACY=1; shift ;;
    --uninstall) UNINSTALL=1; shift ;;
    --verify-only) VERIFY_ONLY=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "ERROR: Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

case "$MODE" in
  symlink|copy) ;;
  *) echo "ERROR: --mode must be 'symlink' or 'copy' (got '$MODE')" >&2; exit 1 ;;
esac

case "$CLIENTS" in
  all|antigravity|agents) ;;
  *) echo "ERROR: --clients must be 'all', 'antigravity', or 'agents' (got '$CLIENTS')" >&2; exit 1 ;;
esac

verify_skill_bundle() {
  echo "==> Verifying unified skill bundle: $SKILL_SRC"
  [[ -f "$SKILL_SRC/SKILL.md" ]] || { echo "ERROR: Missing $SKILL_SRC/SKILL.md" >&2; exit 1; }
  [[ -f "$SKILL_SRC/modules/01-html-research-report.md" ]] || { echo "ERROR: Missing module 01" >&2; exit 1; }
  [[ -f "$SKILL_SRC/modules/02-cross-kernel-obsidian-workflow.md" ]] || { echo "ERROR: Missing module 02" >&2; exit 1; }
  [[ -f "$SKILL_SRC/modules/03-nx-pk-debug-whitebox-probe.md" ]] || { echo "ERROR: Missing module 03" >&2; exit 1; }
  [[ -f "$SKILL_SRC/modules/04-sw-pk-debug-whitebox-probe.md" ]] || { echo "ERROR: Missing module 04" >&2; exit 1; }
  [[ -f "$SKILL_SRC/modules/_MODULE_TEMPLATE.md" ]] || { echo "ERROR: Missing _MODULE_TEMPLATE.md" >&2; exit 1; }

  local required_scripts=(
    "$SKILL_SRC/scripts/scaffold_html_report.py"
    "$SKILL_SRC/scripts/check_html_report.py"
    "$SKILL_SRC/scripts/nx_pk_face_change_probe.py"
    "$SKILL_SRC/scripts/pk_trace_parser.py"
    "$SKILL_SRC/scripts/pk_trace_parts.py"
    "$SKILL_SRC/scripts/pk_model_dump.py"
    "$SKILL_SRC/scripts/pk_chain.py"
    "$SKILL_SRC/scripts/pk_fix_blends_io.py"
  )
  for s in "${required_scripts[@]}"; do
    [[ -f "$s" ]] || { echo "ERROR: Missing script $s" >&2; exit 1; }
  done

  chmod +x "${required_scripts[@]}"

  if command -v python3 >/dev/null 2>&1; then
    python3 -m py_compile "${required_scripts[@]}"
    echo "    [OK] Python helper scripts compiled cleanly."
  fi
  echo "    [OK] Skill bundle structure verified."
}

TARGET_DIRS=()
if [[ "$CLIENTS" == "all" || "$CLIENTS" == "agents" ]]; then
  TARGET_DIRS+=("$HOME/.agents/skills")
fi
if [[ "$CLIENTS" == "all" || "$CLIENTS" == "antigravity" ]]; then
  TARGET_DIRS+=("$HOME/.gemini/config/skills")
fi

install_one() {
  local base_dir="$1"
  local dst="$base_dir/$SKILL_NAME"
  mkdir -p "$base_dir"

  if [[ -L "$dst" ]]; then
    rm -f "$dst"
  elif [[ -e "$dst" ]]; then
    if [[ "$MODE" == "copy" ]]; then
      rm -rf "$dst"
    else
      local backup="${dst}.bak.$(date +%Y%m%d%H%M%S)"
      mv "$dst" "$backup"
      echo "    [WARN] Existing non-symlink directory moved to: $backup"
    fi
  fi

  if [[ "$MODE" == "symlink" ]]; then
    ln -s "$SKILL_SRC" "$dst"
    echo "    [LINKED] $dst -> $SKILL_SRC"
  else
    cp -R "$SKILL_SRC" "$dst"
    echo "    [COPIED] $SKILL_SRC -> $dst"
  fi
}

clean_legacy_one() {
  local base_dir="$1"
  local legacy="$base_dir/$LEGACY_SKILL_NAME"
  if [[ -L "$legacy" ]]; then
    rm -f "$legacy"
    echo "    [CLEANED] Removed legacy symlink: $legacy"
  elif [[ -e "$legacy" ]]; then
    echo "    [SKIP] Legacy path is not a symlink (kept untouched): $legacy"
  fi
}

uninstall_one() {
  local base_dir="$1"
  local dst="$base_dir/$SKILL_NAME"
  if [[ -L "$dst" ]]; then
    rm -f "$dst"
    echo "    [REMOVED] Symlink: $dst"
  elif [[ -d "$dst" ]]; then
    rm -rf "$dst"
    echo "    [REMOVED] Directory: $dst"
  else
    echo "    [OK] Not installed at: $dst"
  fi
}

if [[ "$UNINSTALL" -eq 1 ]]; then
  echo "==> Uninstalling $SKILL_NAME..."
  for d in "${TARGET_DIRS[@]}"; do
    uninstall_one "$d"
  done
  exit 0
fi

verify_skill_bundle
if [[ "$VERIFY_ONLY" -eq 1 ]]; then
  exit 0
fi

echo "==> Installing $SKILL_NAME (mode=$MODE, clients=$CLIENTS)..."
for d in "${TARGET_DIRS[@]}"; do
  install_one "$d"
  if [[ "$CLEAN_LEGACY" -eq 1 ]]; then
    clean_legacy_one "$d"
  fi
done

echo ""
echo "===================================================================="
echo "Unified Skill '$SKILL_NAME' is ready!"
if [[ "$MODE" == "symlink" ]]; then
  echo "Future updates: run 'git pull' inside $REPO_ROOT — no reinstall needed."
fi
echo "===================================================================="
