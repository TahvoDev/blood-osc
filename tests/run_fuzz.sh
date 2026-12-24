#!/usr/bin/env bash
# Reproducible seeded/corruption fuzz runner for the blood-osc package.
# Defaults: 2,000,000 inputs per parser, fixed seeds, one CPU worker via nice.
set -euo pipefail

ROOT=$(cd -- "$(dirname -- "$0")/.." && pwd)
LOG_DIR=${FUZZ_LOG_DIR:-$ROOT/.blood/fuzz}
if [[ -z "${BLOOD_BIN:-}" ]]; then
    if command -v blood >/dev/null 2>&1; then
        BLOOD_BIN=$(command -v blood)
    else
        BLOOD_BIN=$HOME/.blood/toolchains/v0.0.21/blood
    fi
fi
if ! command -v clang >/dev/null 2>&1 && [[ -z "${BLOOD_CC:-}" && -x /usr/lib64/rocm/llvm/bin/clang ]]; then
    export BLOOD_CC=/usr/lib64/rocm/llvm/bin/clang
fi
export BLOOD_JOBS=1
export BLOOD_THREADS=1
export BLOOD_NO_VERDICT_CACHE=1

if [[ -n "${FUZZ_N:-}" ]]; then
    export OSC_FUZZ_N=$FUZZ_N
    export MDNS_FUZZ_N=$FUZZ_N
    export SLIP_FUZZ_N=$FUZZ_N
    export WS_FUZZ_N=$FUZZ_N
fi

NICE_LEVEL=${FUZZ_NICE:-19}
TIMEOUT_SEC=${FUZZ_TIMEOUT:-120}
mkdir -p "$LOG_DIR"

cd "$ROOT"
for filter in "fuzz osc" "fuzz mdns" "fuzz slip" "fuzz websocket"; do
    tag=${filter#fuzz }
    echo "=== $filter (timeout ${TIMEOUT_SEC}s, log $LOG_DIR/proof-$tag.log) ==="
    set +e
    /usr/bin/time -v nice -n "$NICE_LEVEL" timeout "$TIMEOUT_SEC" \
        "$BLOOD_BIN" test -k "$filter" --release --show-output \
        2>&1 | tee "$LOG_DIR/proof-$tag.log"
    rc=${PIPESTATUS[0]}
    set -e
    echo "exit=$rc"
    if [[ $rc -ne 0 ]]; then
        exit "$rc"
    fi
done
