#!/usr/bin/env bash
set -euo pipefail

SKILL_NAMES=("score-to-song")
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

for SKILL_NAME in "${SKILL_NAMES[@]}"; do
  SRC_DIR="$SCRIPT_DIR/$SKILL_NAME"
  DEST_DIR="${HOME}/.claude/skills/$SKILL_NAME"

  if [[ ! -d "$SRC_DIR" ]]; then
    echo "error: source directory not found: $SRC_DIR" >&2
    exit 1
  fi

  mkdir -p "$DEST_DIR/scripts"
  cp "$SRC_DIR/SKILL.md" "$SRC_DIR/TESTS.md" "$DEST_DIR/"
  cp "$SRC_DIR"/scripts/*.py "$DEST_DIR/scripts/"

  echo "installed: $DEST_DIR"
done
