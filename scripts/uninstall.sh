#!/bin/bash
# Remove only a receipt-matching installation and restore the original drivers.
set -euo pipefail
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly SCRIPT_DIR
exec python3 -I -S -B "$SCRIPT_DIR/driver_manager.py" uninstall "$@"
