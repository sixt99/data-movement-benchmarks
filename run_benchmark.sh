export ASCEND_RT_VISIBLE_DEVICES=7

# NPU
source /usr/local/Ascend/ascend-toolkit/latest/set_env.sh
cmake -S . -B build-npu -DCMAKE_ASC_RUN_MODE=npu -DCMAKE_ASC_ARCHITECTURES=dav-2201
cmake --build build-npu -j

./build-npu/mte2_fixpipe_contention mte2 1000
./build-npu/mte2_fixpipe_contention fix 1000
./build-npu/mte2_fixpipe_contention overlap 1000
msprof ./build-npu/mte2_fixpipe_contention mte2 1000
msprof ./build-npu/mte2_fixpipe_contention fix 1000
msprof ./build-npu/mte2_fixpipe_contention overlap 1000
exit


# SIMULATOR
source /usr/local/Ascend/ascend-toolkit/latest/set_env.sh
cmake -S . -B build-sim \
    -DCMAKE_ASC_RUN_MODE=sim \
    -DCMAKE_ASC_ARCHITECTURES=dav-2201 \
    -DASCEND_SOC_VERSION=Ascend910B1
cmake --build build-sim -j

export LD_LIBRARY_PATH="${ASCEND_HOME_PATH}/simulator/Ascend910B1/lib:${LD_LIBRARY_PATH}"

msprof op simulator --soc-version=Ascend910B1 ./build-sim/mte2_fixpipe_contention mte2 10
msprof op simulator --soc-version=Ascend910B1 ./build-sim/mte2_fixpipe_contention fix 10
msprof op simulator --soc-version=Ascend910B1 ./build-sim/mte2_fixpipe_contention overlap 5
