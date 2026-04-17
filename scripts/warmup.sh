#!/usr/bin/env bash
# Pre-clone lore + kernel git caches (same paths as the running app). Optional before first UI load.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
export PYTHONPATH="${PYTHONPATH:-$ROOT}"
python3 -c "
import asyncio
from src.fetcher.lore import fetch_all_lore_messages
from src.fetcher.git import fetch_all_kernel_logs

async def main():
    await fetch_all_lore_messages()
    await fetch_all_kernel_logs()

asyncio.run(main())
print('Warmup: lore + kernel caches updated under .cache/')
"
