set -euo pipefail
export ASCEND_RT_VISIBLE_DEVICES=7

# Build
source /usr/local/Ascend/ascend-toolkit/latest/set_env.sh
cmake -S . -B build-npu \
    -DCMAKE_ASC_RUN_MODE=npu \
    -DCMAKE_ASC_ARCHITECTURES=dav-2201
cmake --build build-npu -j



for repetitions in 10 100 1000; do 
    repetitions_datain=$((repetitions * 5)) # We need to make sure that FIXPIPE is fully covered

    # Isolated transfers
    msprof ./build-npu/mte2_fixpipe_contention fix $repetitions
    msprof ./build-npu/mte2_fixpipe_contention mte2 $repetitions
    msprof ./build-npu/mte2_fixpipe_contention mte2 strided $repetitions
    msprof ./build-npu/mte2_fixpipe_contention mte2 nd2nz $repetitions
    
    # Overlapped transfers
    msprof ./build-npu/mte2_fixpipe_contention overlap $repetitions_datain $repetitions
    msprof ./build-npu/mte2_fixpipe_contention overlap strided $repetitions_datain $repetitions
    msprof ./build-npu/mte2_fixpipe_contention overlap nd2nz $repetitions_datain $repetitions
done