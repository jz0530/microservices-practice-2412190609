#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONIOENCODING=utf-8
exec "${PYTHON:-python}" scripts/scaling-test.py
