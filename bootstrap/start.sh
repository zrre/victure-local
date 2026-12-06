#!/bin/bash
set -euo pipefail
python /app/victure_global.py &
global_pid=$!
python /app/victure_getsrv.py &
getsrv_pid=$!
cleanup() {
    kill "$global_pid" "$getsrv_pid" 2>/dev/null || true
    wait "$global_pid" "$getsrv_pid" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 0' TERM INT
# A stopped listener is a container failure, even if its process exits zero.
wait -n "$global_pid" "$getsrv_pid" || true
exit 1
