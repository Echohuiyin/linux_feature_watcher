#!/usr/bin/env bash
# One-command container deployment for local usage.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if command -v docker >/dev/null 2>&1; then
  if docker compose version >/dev/null 2>&1; then
    exec docker compose up -d --build
  fi
  if command -v docker-compose >/dev/null 2>&1; then
    exec docker-compose up -d --build
  fi
fi

if command -v podman >/dev/null 2>&1; then
  exec podman compose up -d --build
fi

cat <<'EOF' >&2
No container runtime found.

Install Docker Desktop/Engine (recommended), then verify:
  docker --version
  docker compose version

On WSL2, ensure Docker Desktop's WSL integration is enabled.
Then rerun:
  ./scripts/deploy.sh
EOF
exit 127
