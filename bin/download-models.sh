#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
source bin/network.sh
.venv/bin/python -u bin/fetch_cn.py
exec .venv/bin/python -u bin/prepare_models.py
