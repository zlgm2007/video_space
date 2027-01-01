#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
source bin/network.sh
exec /usr/bin/python3 bin/service.py start
