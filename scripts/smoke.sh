#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 scripts/lab.py benchmark --classes 100 --changes 0 1 10 --repeats 1
python3 scripts/lab.py api-demo
