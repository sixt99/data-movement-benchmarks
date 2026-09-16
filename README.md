# GM-to-L1 / L0C-to-GM microbenchmark

This Ascend 910B (`dav-2201`) benchmark measures three cases:

1. `mte2`: contiguous GM -> L1 on MTE2
2. `fix`: L0C -> GM on Fixpipe
3. `overlap`: issue one MTE2 and one FIX transfer per launch, then wait for both
   before starting the next launch

Each transfer has a 64 KiB payload. Select the GM -> L1 operation with an
optional argument immediately after the mode:

- `contiguous` (default): standard contiguous `DataCopy`
- `strided`: 2,048 32-byte bursts with a 32-byte source gap
- `nd2nz`: a 128 x 128 float ND-to-NZ transfer, emitted as
  `MOV_OUT_TO_L1_MULTI_ND2NZ` on Ascend 910B

The command forms are:

```text
mte2 [contiguous|strided|nd2nz] [data-in-repetitions]
fix [data-out-repetitions]
overlap [contiguous|strided|nd2nz] [data-in-repetitions] [data-out-repetitions]
```

If `overlap` receives one repetition count, it uses that count for both
directions. With two counts, the first `min(data-in, data-out)` launches overlap;
any remaining launches run only in the direction with the larger count.

This is a transfer-only benchmark. The GM source and L0C source are allocated but
deliberately left uninitialized, so both engines transfer unspecified payload
data. Do not use the output for correctness checks. Avoiding source
initialization also keeps setup transfers and MMAD instructions out of the
profile.

The executable is intentionally silent and does not measure host-side elapsed
time. The overlap mode runs on one AI Core. Each launch allows its MTE2 and FIX
transfers to overlap, then drains both pipelines before the next launch.

## Build and run on hardware

Run these commands from this directory. Keep hardware and simulator builds in
separate directories because `CMAKE_ASC_RUN_MODE` is cached by CMake.

```bash
source /usr/local/Ascend/ascend-toolkit/latest/set_env.sh
cmake -S . -B build-npu -DCMAKE_ASC_RUN_MODE=npu -DCMAKE_ASC_ARCHITECTURES=dav-2201
cmake --build build-npu -j

./build-npu/mte2_fixpipe_contention mte2 1000
./build-npu/mte2_fixpipe_contention mte2 strided 1000
./build-npu/mte2_fixpipe_contention mte2 nd2nz 1000
./build-npu/mte2_fixpipe_contention fix 1000
./build-npu/mte2_fixpipe_contention overlap 1000
./build-npu/mte2_fixpipe_contention overlap strided 1000 500
./build-npu/mte2_fixpipe_contention overlap nd2nz 1000 500
```

## Build and run with the simulator

The simulator build links `runtime_camodel` and `npu_drv`. `ASCEND_SOC_VERSION`
must match both the simulator library directory and the value passed to
`msprof`; it defaults to `Ascend910B1`.

```bash
source /usr/local/Ascend/ascend-toolkit/latest/set_env.sh
cmake -S . -B build-sim \
    -DCMAKE_ASC_RUN_MODE=sim \
    -DCMAKE_ASC_ARCHITECTURES=dav-2201 \
    -DASCEND_SOC_VERSION=Ascend910B1
cmake --build build-sim -j

export LD_LIBRARY_PATH="${ASCEND_HOME_PATH}/simulator/Ascend910B1/lib:${LD_LIBRARY_PATH}"

msprof op simulator --soc-version=Ascend910B1 \
    ./build-sim/mte2_fixpipe_contention mte2 10
msprof op simulator --soc-version=Ascend910B1 \
    ./build-sim/mte2_fixpipe_contention fix 10
msprof op simulator --soc-version=Ascend910B1 \
    ./build-sim/mte2_fixpipe_contention overlap 10
msprof op simulator --soc-version=Ascend910B1 \
    ./build-sim/mte2_fixpipe_contention overlap strided 10 5
msprof op simulator --soc-version=Ascend910B1 \
    ./build-sim/mte2_fixpipe_contention overlap nd2nz 10 5
```

Start with a small repetition count in CAmodel because simulation is much
slower than hardware. Increase it only after a smoke test succeeds. The root
user warning from `msprof` is unrelated to benchmark initialization, but using
a regular user is recommended.

Compare the MTE2 and FIX pipeline durations in `overlap` with their standalone
baselines.

Each repetition uses a new GM source and Fixpipe destination region. Use real
hardware for contention conclusions; CAmodel is mainly useful for checking the
instruction and pipeline schedule.
