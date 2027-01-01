#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
source bin/network.sh
[[ -x .venv/bin/python ]] || uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python 'mflux==0.26.0' 'torch==2.13.0' 'mlx==0.32.5'
uv pip check --python .venv/bin/python
.venv/bin/mflux-generate-z-image-turbo --help >/dev/null
echo 'MFLUX 命令自检通过'
