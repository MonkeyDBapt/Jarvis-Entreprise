#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUNTIME_DIR="$ROOT/.runtime"
HERMES_DIR="$RUNTIME_DIR/hermes-agent"
HERMES_VERSION="v1.1.1"

command -v git >/dev/null 2>&1 || { echo "Erreur: git est requis."; exit 1; }
command -v uv >/dev/null 2>&1 || { echo "Erreur: uv est requis. Installe-le avant de relancer ce script."; exit 1; }

mkdir -p "$RUNTIME_DIR"

if [ -d "$HERMES_DIR/.git" ]; then
  echo "Hermes déjà présent: $HERMES_DIR"
else
  git init --quiet "$HERMES_DIR"
  git -C "$HERMES_DIR" remote add origin https://github.com/NousResearch/hermes-agent.git
fi

cd "$HERMES_DIR"
# Some Hermes files exceed the 260 characters Windows accepts by default.
git config core.longpaths true
if ! git rev-parse --quiet --verify "refs/tags/${HERMES_VERSION}" >/dev/null; then
  echo "Téléchargement de Hermes ${HERMES_VERSION}..."
  # Only this version: the whole history is several times larger.
  git fetch --depth 1 --no-tags origin "refs/tags/${HERMES_VERSION}:refs/tags/${HERMES_VERSION}"
fi
# uv may have rewritten its lock file, which would block the change of version.
if git rev-parse --quiet --verify HEAD >/dev/null; then
  git checkout --quiet -- uv.lock
fi
git checkout --quiet --detach "$HERMES_VERSION"
uv sync

PYTHON_BIN="$(uv run python -c 'import sys; print(sys.executable)')"
"$PYTHON_BIN" -c 'from run_agent import AIAgent; print("Hermes import OK")'

echo
printf 'Hermes installé et vérifié dans: %s\n' "$HERMES_DIR"
printf 'Python Hermes: %s\n' "$PYTHON_BIN"
printf 'Version Hermes (pinned): %s\n' "$HERMES_VERSION"
printf 'Installed package version: '
uv run python -c 'from importlib.metadata import version; print(version("hermes-agent"))'
