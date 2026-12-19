#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
unset RECSYS_DIR
source .venv/bin/activate
python -u test_service.py 2>&1 | tee test_service.log
