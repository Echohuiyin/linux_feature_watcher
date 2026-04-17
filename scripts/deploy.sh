#!/usr/bin/env bash
# One-command Docker deployment (build + detach + print URL).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
exec docker compose up -d --build
