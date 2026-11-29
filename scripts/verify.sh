#!/bin/bash
# Enumerate the expected reader without displaying card or certificate details.
set -euo pipefail
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly SCRIPT_DIR
[[ "$(uname -s)" == "Darwin" ]] || { echo "macOS only." >&2; exit 1; }
BUNDLE=/usr/local/libexec/SmartCardServices/drivers/ifd-ez.bundle
[[ -d "$BUNDLE" && ! -L "$BUNDLE" ]] || { echo "Driver is not installed." >&2; exit 1; }
/usr/bin/codesign --verify --deep --strict "$BUNDLE"
exec python3 -I -S "$SCRIPT_DIR/verify_pcsc.py"
