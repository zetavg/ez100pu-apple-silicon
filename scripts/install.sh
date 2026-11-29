#!/bin/bash
# Validate and install a reviewed local artifact; preserve existing drivers.
set -euo pipefail
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly SCRIPT_DIR
# Isolated Python ignores PYTHONPATH, user packages and Python startup settings.
exec python3 -I -S "$SCRIPT_DIR/driver_manager.py" install "$@"
