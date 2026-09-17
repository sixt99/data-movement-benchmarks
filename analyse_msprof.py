#!/usr/bin/env python3
"""Append the newest msprof result to results.csv, then remove the profile."""

import argparse
import csv
import shutil
from pathlib import Path


PAYLOAD_BYTES = 64 * 1024
MTE2_KINDS = {"contiguous", "strided", "nd2nz", "fconv-b"}
MISSING_VALUE = "None"
RESULT_COLUMNS = [
    "Profile time",
    "Profile ID",
    "Cores",
    "Repetitions",
    "Scenario",
    "MTE2 type",
    "Data-in reps",
    "Data-out reps",
    "MTE2 duration (us)",
    "FIX duration (us)",
    "Kernel duration (us)",
    "MTE2 bandwidth per core (GB/s)",
    "FIX bandwidth per core (GB/s)",
]
OLD_RESULT_COLUMNS = [
    column.replace(" bandwidth per core ", " bandwidth ")
    for column in RESULT_COLUMNS
]
LEGACY_RESULT_COLUMNS = [column for column in OLD_RESULT_COLUMNS if column != "Cores"]
LOWERCASE_CORES_RESULT_COLUMNS = [
    "cores" if column == "Cores" else column for column in OLD_RESULT_COLUMNS
]


def parse_configuration(mode, arguments):
    mte2_type = "contiguous"
    if arguments and arguments[0] in MTE2_KINDS:
        if mode == "fix":
            raise ValueError("fix does not accept an MTE2 type")
        mte2_type = arguments.pop(0)

    try:
        counts = [int(value) for value in arguments]
    except ValueError as error:
        raise ValueError("repetition counts must be integers") from error
    if any(count <= 0 for count in counts):
        raise ValueError("repetition counts must be positive")
    if len(counts) > (2 if mode == "overlap" else 1):
        raise ValueError(f"too many repetition counts for {mode}")

    first = counts[0] if counts else 1000
    second = counts[1] if len(counts) == 2 else first
    if mode == "fix":
        return first, "isolated FIX", MISSING_VALUE, 0, first
    if mode == "mte2":
        return first, "isolated MTE2", mte2_type, first, 0
    return second, "overlap", mte2_type, first, second


def find_latest_profile(directory):
    profiles = []
    for path in directory.glob("PROF_*"):
        parts = path.name.split("_", 3)
        if path.is_dir() and len(parts) == 4 and parts[2].isdigit():
            profiles.append(path)
    if not profiles:
        raise FileNotFoundError(f"no PROF_* directory found in {directory}")
    return max(profiles, key=lambda path: int(path.name.split("_", 3)[2]))


def read_metrics(profile):
    summaries = list(profile.rglob("op_summary_*.csv"))
    if not summaries:
        raise FileNotFoundError(f"no op_summary_*.csv found in {profile}")

    with max(summaries, key=lambda path: path.stat().st_mtime_ns).open(
        newline="", encoding="utf-8-sig"
    ) as source:
        rows = list(csv.DictReader(source))
    if not rows:
        raise ValueError("op summary contains no rows")

    row = max(rows, key=lambda item: float(item["Task Duration(us)"]))
    return (
        float(row["aic_mte2_time(us)"]),
        float(row["aic_fixpipe_time(us)"]),
        float(row["Task Duration(us)"]),
    )


def bandwidth(duration, repetitions):
    if repetitions == 0:
        return MISSING_VALUE
    if duration <= 0:
        raise ValueError("pipeline duration must be positive")
    return f"{PAYLOAD_BYTES * repetitions / duration / 1000:.6f}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("fix", "mte2", "overlap"))
    parser.add_argument("benchmark_args", nargs="*")
    parser.add_argument("--cores", type=int, default=1)
    parser.add_argument("--profiles-dir", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, default=Path("results.csv"))
    args = parser.parse_args()
    if args.cores <= 0:
        parser.error("--cores must be positive")

    try:
        configuration = parse_configuration(args.mode, args.benchmark_args)
        repetitions, scenario, mte2_type, data_in, data_out = configuration
        profile = find_latest_profile(args.profiles_dir)
        _, _, profile_time, profile_id = profile.name.split("_", 3)

        existing_ids = set()
        if args.output.exists() and args.output.stat().st_size:
            with args.output.open(newline="", encoding="utf-8") as source:
                reader = csv.DictReader(source)
                existing_rows = list(reader)
                if reader.fieldnames == LEGACY_RESULT_COLUMNS:
                    for row in existing_rows:
                        row["Cores"] = "1"
                    update_message = "added Cores and renamed bandwidth columns"
                elif reader.fieldnames == LOWERCASE_CORES_RESULT_COLUMNS:
                    for row in existing_rows:
                        row["Cores"] = row.pop("cores")
                    update_message = "normalized Cores and renamed bandwidth columns"
                elif reader.fieldnames == OLD_RESULT_COLUMNS:
                    update_message = "renamed bandwidth columns"
                elif reader.fieldnames == RESULT_COLUMNS:
                    update_message = None
                else:
                    raise ValueError(
                        f"{args.output} has an unexpected header: "
                        f"{reader.fieldnames!r}"
                    )

                if update_message:
                    for row in existing_rows:
                        row["MTE2 bandwidth per core (GB/s)"] = row.pop(
                            "MTE2 bandwidth (GB/s)"
                        )
                        row["FIX bandwidth per core (GB/s)"] = row.pop(
                            "FIX bandwidth (GB/s)"
                        )
                    with args.output.open("w", newline="", encoding="utf-8") as destination:
                        writer = csv.DictWriter(destination, fieldnames=RESULT_COLUMNS)
                        writer.writeheader()
                        writer.writerows(existing_rows)
                    print(f"Updated {args.output}: {update_message}.")
                existing_ids = {
                    (row["Profile time"], row["Profile ID"]) for row in existing_rows
                }

        identity = (profile_time, profile_id)
        if identity not in existing_ids:
            mte2_duration, fix_duration, kernel_duration = read_metrics(profile)
            row = [
                profile_time,
                profile_id,
                args.cores,
                repetitions,
                scenario,
                mte2_type,
                data_in,
                data_out,
                mte2_duration,
                fix_duration,
                kernel_duration,
                bandwidth(mte2_duration, data_in),
                bandwidth(fix_duration, data_out),
            ]
            args.output.parent.mkdir(parents=True, exist_ok=True)
            write_header = not args.output.exists() or args.output.stat().st_size == 0
            with args.output.open("a", newline="", encoding="utf-8") as destination:
                writer = csv.writer(destination)
                if write_header:
                    writer.writerow(RESULT_COLUMNS)
                writer.writerow(row)
            print(f"Appended {profile.name} to {args.output}.")
        else:
            print(f"Already recorded {profile.name}.")

        shutil.rmtree(profile)
        print(f"Removed {profile}.")
    except (KeyError, OSError, ValueError) as error:
        parser.exit(1, f"error: {error}\n")


if __name__ == "__main__":
    main()
