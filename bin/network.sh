# 项目内使用 Shadowsocks 的 HTTP 转接，避免修改全局网络设置。
export PATH="$HOME/.local/bin:/opt/homebrew/bin:$PATH"
if nc -z -w 1 127.0.0.1 1087 2>/dev/null && nc -z -w 1 127.0.0.1 1086 2>/dev/null; then
  export HTTP_PROXY=http://127.0.0.1:1087
  export HTTPS_PROXY="$HTTP_PROXY" ALL_PROXY="$HTTP_PROXY"
  export http_proxy="$HTTP_PROXY" https_proxy="$HTTP_PROXY" all_proxy="$HTTP_PROXY"
  echo '使用 Shadowsocks 本地转接 127.0.0.1:1087'
fi
export NO_PROXY="localhost,127.0.0.1,::1,${NO_PROXY:-}"
export no_proxy="$NO_PROXY"
export UV_HTTP_TIMEOUT=600 UV_HTTP_RETRIES=5
export UV_NO_CONFIG=1 UV_DEFAULT_INDEX=https://pypi.org/simple
export PIP_INDEX_URL=https://pypi.org/simple
export HF_HUB_DOWNLOAD_TIMEOUT=300 HF_HUB_ETAG_TIMEOUT=30
