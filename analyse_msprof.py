get the last PROF* file that has been generated
    get the date and id of the PROF (split with _ and get the third and fourth element)
        if this profile experiment is NEW in our csv file, then
            Write the configruation into a .csv file
            From its op summary .csv (for instance /root/data-movement-benchmarks/PROF_000001_20260916142755379_IODKDAEMOCLMLEPA/mindstudio_profiler_output/op_summary_20260916142758.csv) please get MTE2 bandwitdh and FIXPIPE bandwidsth
            




        

        remove the profiling experiment


At the end, you should get a .csv like this. Also add the time and id to the csv. The csv should progressively grow a mesura que we process PROF files

               Repetitions    Scenario         MTE2 type     Data-in reps    Data-out reps    MTE2 duration    FIX duration    Kernel duration
  ━━━━━━━━━━━━━  ━━━━━━━━━━━━━━━  ━━━━━━━━━━━━  ━━━━━━━━━━━━━━  ━━━━━━━━━━━━━━━  ━━━━━━━━━━━━━━━  ━━━━━━━━━━━━━━  ━━━━━━━━━━━━━━━━━
            10    isolated FIX     —                        0               10                —
  ─────────────  ───────────────  ────────────  ──────────────  ───────────────  ───────────────  ──────────────  ─────────────────
            10    isolated MTE2    contiguous              10                0                                —
  ─────────────  ───────────────  ────────────  ──────────────  ───────────────  ───────────────  ──────────────  ─────────────────
            10    isolated MTE2    strided                 10                0                                —
  ─────────────  ───────────────  ────────────  ──────────────  ───────────────  ───────────────  ──────────────  ─────────────────
            10    isolated MTE2    ND2NZ                   10                0                                —
  ─────────────  ───────────────  ────────────  ──────────────  ───────────────  ───────────────  ──────────────  ─────────────────
            10    overlap          contiguous              50               10