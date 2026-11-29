#!/bin/bash
# Install an explicitly selected, locally built driver. Never run a build as root.
set -euo pipefail
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
unset CDPATH
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
exec /usr/bin/env -i PATH="$PATH" LC_ALL=C /usr/bin/perl "$SCRIPT_DIR/driver-manager.pl" install "$@"
