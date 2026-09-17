#!/usr/bin/env bash

set -euo pipefail
export ASCEND_RT_VISIBLE_DEVICES=7

cores=1
if [[ ${1:-} == "--cores" && $# == 2 ]]; then
    cores=$2
elif (( $# != 0 )); then
    echo "Usage: $0 [--cores N]" >&2
    exit 2
fi
if [[ ! $cores =~ ^[1-9][0-9]*$ ]]; then
    echo "error: --cores must be a positive integer" >&2
    exit 2
fi

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
cd "$script_dir"

# Build
source /usr/local/Ascend/ascend-toolkit/latest/set_env.sh
cmake -S . -B build-npu \
    -DCMAKE_ASC_RUN_MODE=npu \
    -DCMAKE_ASC_ARCHITECTURES=dav-2201
cmake --build build-npu -j

run_profile() {
    msprof ./build-npu/mte2_fixpipe_contention "$@" --cores "$cores"
    python3 analyse_msprof.py "$@" --cores "$cores"
}

for repetitions in 10000; do
    repetitions_datain=$((repetitions * 5)) # We need to make sure that FIXPIPE is fully covered

    # Isolated transfers
    run_profile fix "$repetitions"
    run_profile mte2 "$repetitions"
    run_profile mte2 strided "$repetitions"
    run_profile mte2 nd2nz "$repetitions"
    run_profile mte2 fconv-b "$repetitions"

    # Overlapped transfers
    run_profile overlap "$repetitions_datain" "$repetitions"
    run_profile overlap strided "$repetitions_datain" "$repetitions"
    run_profile overlap nd2nz "$repetitions_datain" "$repetitions"
    run_profile overlap fconv-b "$repetitions_datain" "$repetitions"
done
