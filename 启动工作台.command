#!/bin/zsh
set -eu
cd "${0:A:h}"
./bin/start.sh
if [[ "${NO_BROWSER:-0}" != 1 ]]; then
  open "http://127.0.0.1:${PORT:-9077}"
fi
