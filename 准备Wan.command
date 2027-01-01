#!/bin/zsh
set -eu
cd "${0:A:h}"
if [[ ! -x .venv/bin/mflux-generate-z-image-turbo || ! -f .wan/lib/python3.12/site-packages/mlx_video/models/wan_2/generate.py ]]; then
  ./安装引擎.command
fi
echo '将续传并校验 MFLUX 4 bit、Wan 5B 4 bit 和 UMT5 分词器，已有分段会保留。'
exec ./bin/download-models.sh
