#!/usr/bin/env bash
# One-command container deployment for local usage.
# Requires Docker Compose v2 (`docker compose`). Legacy `docker-compose` v1
# breaks on Docker Engine 29+ with KeyError: 'ContainerConfig'.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if command -v docker >/dev/null 2>&1; then
  if docker compose version >/dev/null 2>&1; then
    exec docker compose up -d --build
  fi
  if command -v docker-compose >/dev/null 2>&1; then
    cat <<'EOF' >&2
ERROR: This system has only legacy "docker-compose" (v1), which is incompatible
with Docker Engine 29+ (error: KeyError: 'ContainerConfig').

Install Compose v2, then rerun:

  Ubuntu 22.04 / Debian:
    sudo apt-get update && sudo apt-get install -y docker-compose-v2

  Or use Docker's package: docker-compose-plugin

Then verify:
  docker compose version

EOF
    exit 1
  fi
fi

if command -v podman >/dev/null 2>&1; then
  if podman compose version >/dev/null 2>&1; then
    exec podman compose up -d --build
  fi
fi

cat <<'EOF' >&2
No usable container compose command found.

Install Docker with Compose v2, then verify:
  docker compose version

On Ubuntu 22.04:
  sudo apt-get install -y docker-compose-v2

Then rerun:
  ./scripts/deploy.sh
EOF
exit 127
