#!/bin/zsh
set -eu
cd "${0:A:h}"
source bin/network.sh
./bin/install-mflux.sh
[[ -x .wan/bin/python ]] || uv venv --python 3.12 .wan
uv pip install --python .wan/bin/python git+https://github.com/Blaizzy/mlx-video.git@87db56a51758fefb748a359b90a5283bb8ba4837 'torch==2.13.0' 'mlx==0.32.5' sentencepiece 'numba>=0.61' 'numpy<2.4'
.wan/bin/python -m mlx_video.models.wan_2.generate --help >/dev/null
echo 'MLX-Video 已就绪。双击「准备Wan.command」下载预量化权重。'
