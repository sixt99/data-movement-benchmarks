# MTE2 and Fixpipe bandwidth benchmark

This benchmark measures data movement on an Ascend 910B (`dav-2201`) AI Core.
It supports three modes:

- `mte2`: copy data from GM to L1.
- `fix`: copy data from L0C to GM with Fixpipe.
- `overlap`: start one MTE2 transfer and one Fixpipe transfer in the same loop
  iteration, then wait for both before continuing.

The executable launches one kernel. Repetitions happen inside that kernel; they
are not separate kernel launches.

## MTE2 transfer types

Every transfer moves a 64 KiB payload:

- `contiguous` (default): one contiguous GM-to-L1 copy.
- `strided`: 2,048 blocks of 32 bytes, with a 32-byte gap between source
  blocks. It moves 64 KiB but spans 131,040 bytes of GM.
- `nd2nz`: one 128 x 128 float ND-to-NZ transfer.
- `fconv-b`: an ND-to-NZ transfer shaped like the common fconv B-input path.
  It copies eight height rows, 16 channels, and 128 floats per row. Adjacent
  floats are 4 bytes apart, height rows are 128 elements apart, and channels
  are 1,024 elements apart in GM.

## Usage

```text
mte2 [contiguous|strided|nd2nz|fconv-b] [data-in-repetitions] [--cores N]
fix [data-out-repetitions] [--cores N]
overlap [contiguous|strided|nd2nz|fconv-b] [data-in-repetitions] [data-out-repetitions] [--cores N]
```

If no repetition count is given, the default is 1,000.

`--cores N` launches the same workload on `N` AI Cores. It is a runtime option,
so changing it does not require rebuilding. The default is one core. Each core
uses its own GM region, so memory use is multiplied by the core count.

In `overlap` mode, one count is used for both directions. With two counts, the
first `min(data-in, data-out)` loop iterations contain both transfers. The
remaining iterations contain only the direction with more repetitions.

Examples:

```bash
./build-npu/mte2_fixpipe_contention mte2 1000
./build-npu/mte2_fixpipe_contention mte2 strided 1000
./build-npu/mte2_fixpipe_contention mte2 nd2nz 1000
./build-npu/mte2_fixpipe_contention mte2 fconv-b 1000
./build-npu/mte2_fixpipe_contention fix 1000
./build-npu/mte2_fixpipe_contention overlap 5000 1000
./build-npu/mte2_fixpipe_contention overlap strided 5000 1000
./build-npu/mte2_fixpipe_contention overlap nd2nz 5000 1000
./build-npu/mte2_fixpipe_contention overlap fconv-b 5000 1000
./build-npu/mte2_fixpipe_contention overlap fconv-b 5000 1000 --cores 20
```

## Memory use

Each repetition reads from or writes to a different GM region. Memory use
therefore grows with the repetition count. The local L1 and L0C buffers are
reused.

The profiling sweep uses 3,000 repetitions for isolated transfers. For overlap
cases, it uses 15,000 MTE2 repetitions and 3,000 Fixpipe repetitions. At the
largest tested core count (20), the approximate allocations are:

- isolated Fixpipe: 3.93 GB of output;
- isolated contiguous, ND2NZ, or fconv-b MTE2: 3.93 GB of input;
- isolated strided MTE2: 7.86 GB of input;
- contiguous, ND2NZ, or fconv-b overlap: 19.66 GB of input and 3.93 GB of
  output, or 23.59 GB total;
- strided overlap: 39.31 GB of input and 3.93 GB of output, or 43.24 GB total.

An allocation can fail if the device does not have enough free memory. Using a
smaller repetition count reduces memory use.

## Build on hardware

```bash
source /usr/local/Ascend/ascend-toolkit/latest/set_env.sh
cmake -S . -B build-npu \
    -DCMAKE_ASC_RUN_MODE=npu \
    -DCMAKE_ASC_ARCHITECTURES=dav-2201
cmake --build build-npu -j
```

## Run the profiling sweep

```bash
./run_tests.sh
```

The script currently:

- selects device 7;
- tests every core count from 1 through 20;
- runs 3,000 repetitions for the isolated cases;
- runs 15,000 MTE2 and 3,000 Fixpipe repetitions for the overlap cases;
- profiles contiguous, strided, ND2NZ, and fconv-b MTE2 transfers;
- appends the measurements to `results.csv`;
- removes each profiler output directory after extracting its measurements.

The reported bandwidth is per-core bandwidth in decimal GB/s, calculated as
`64 KiB * repetitions / pipeline duration`. Compare bandwidth or time per
repetition when two runs use different repetition counts. In the overlap
sweep, Fixpipe is covered by MTE2 activity, but most MTE2 transfers run after
Fixpipe has finished.

## Build and run with the simulator

Keep simulator and hardware builds in separate directories because CMake caches
the run mode.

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
```

CAmodel is much slower than hardware, so start with a small repetition count.
Use real hardware for bandwidth and contention conclusions.

## Data correctness

The GM and L0C sources are deliberately left uninitialized. This keeps setup
transfers and MMAD instructions out of the profile. The benchmark measures data
movement only; do not use its output for correctness checks.
