#!/usr/bin/env bash
# Builds (if needed) and runs the `sedrix` binary, forwarding all arguments to it.
# Usage: ./sedrix.sh --project test_fixtures/file_read_test.txt
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"
exec cargo run --quiet --package sedrix -- "$@"
