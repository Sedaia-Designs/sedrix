#!/usr/bin/env bash
# Builds (if needed) and runs the `sedrix` binary, forwarding all arguments to it.
# Usage: ./sedrix.sh --project .
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"
exec cargo run --quiet --package sedrix -- "$@"
