#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<EOF
Usage: $(basename "$0") <project_docs_dir> <obsidian_vault_dir> [vault_project_name]

Create a live symlink inside <obsidian_vault_dir>/Projects/<vault_project_name>
pointing to your project repository's docs/ folder (zero-copy Obsidian sync).

Example:
  $(basename "$0") ~/workspace/my-cad-project/docs ~/Obsidian/CAD-Lab-Vault my-cad-project
EOF
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" || $# -lt 2 ]]; then
  usage
  exit $([[ $# -lt 2 && "${1:-}" != "-h" && "${1:-}" != "--help" ]] && echo 1 || echo 0)
fi

SRC_RAW="$1"
VAULT_RAW="$2"
LINK_NAME="${3:-}"

if [[ ! -d "$SRC_RAW" ]]; then
  echo "ERROR: Source docs directory does not exist: $SRC_RAW" >&2
  exit 1
fi

if [[ ! -d "$VAULT_RAW" ]]; then
  echo "ERROR: Obsidian vault directory does not exist: $VAULT_RAW" >&2
  exit 1
fi

SRC_ABS="$(cd "$SRC_RAW" && pwd)"
VAULT_ABS="$(cd "$VAULT_RAW" && pwd)"

if [[ -z "$LINK_NAME" ]]; then
  BASE="$(basename "$SRC_ABS")"
  if [[ "$BASE" == "docs" ]]; then
    LINK_NAME="$(basename "$(dirname "$SRC_ABS")")"
  else
    LINK_NAME="$BASE"
  fi
fi

PROJECTS_DIR="$VAULT_ABS/Projects"
TARGET_LINK="$PROJECTS_DIR/$LINK_NAME"
mkdir -p "$PROJECTS_DIR"

if [[ -L "$TARGET_LINK" ]]; then
  EXISTING="$(readlink "$TARGET_LINK")"
  if [[ "$EXISTING" == "$SRC_ABS" ]]; then
    echo "[OK] Symlink already points to target: $TARGET_LINK -> $SRC_ABS"
    exit 0
  fi
  echo "[INFO] Updating existing symlink: $TARGET_LINK ($EXISTING -> $SRC_ABS)"
  rm "$TARGET_LINK"
elif [[ -e "$TARGET_LINK" ]]; then
  echo "ERROR: $TARGET_LINK already exists and is not a symlink. Refusing to overwrite." >&2
  exit 1
fi

ln -s "$SRC_ABS" "$TARGET_LINK"
echo "[OK] Linked project docs into Obsidian vault:"
echo "     $TARGET_LINK -> $SRC_ABS"
echo "     Canvas file-node prefix for this project: Projects/$LINK_NAME/assets/..."
