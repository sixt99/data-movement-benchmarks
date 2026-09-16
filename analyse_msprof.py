#!/usr/bin/env python3
"""Append the newest msprof result to results.csv and remove its PROF directory."""

from __future__ import annotations

import argparse
import csv
import math
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path


MTE2_KINDS = {"contiguous", "strided", "nd2nz"}
PAYLOAD_BYTES = 64 * 1024
BASE_RESULT_COLUMNS = [
    "Profile time",
    "Profile ID",
    "Repetitions",
    "Scenario",
    "MTE2 type",
    "Data-in reps",
    "Data-out reps",
    "MTE2 duration (us)",
    "FIX duration (us)",
    "Kernel duration (us)",
]
OLD_DERIVED_RESULT_COLUMNS = [
    "MTE2 duration per transfer (us)",
    "FIX duration per transfer (us)",
    "Kernel duration per loop (us)",
]
DERIVED_RESULT_COLUMNS = [
    "MTE2 bandwidth (GB/s)",
    "FIX bandwidth (GB/s)",
    "Kernel duration per loop (us)",
]
RESULT_COLUMNS = BASE_RESULT_COLUMNS + DERIVED_RESULT_COLUMNS
OLD_RESULT_COLUMNS = BASE_RESULT_COLUMNS + OLD_DERIVED_RESULT_COLUMNS
PROFILER_COLUMNS = {
    "MTE2 duration (us)": "aic_mte2_time(us)",
    "FIX duration (us)": "aic_fixpipe_time(us)",
    "Kernel duration (us)": "Task Duration(us)",
}


@dataclass(frozen=True)
class Configuration:
    repetitions: int
    scenario: str
    mte2_type: str
    data_in_reps: int
    data_out_reps: int


def positive_integer(value: str) -> int:
    try:
        result = int(value)
    except ValueError as error:
        raise ValueError(f"invalid repetition count: {value!r}") from error
    if result <= 0:
        raise ValueError("repetition counts must be positive")
    return result


def parse_configuration(mode: str, arguments: list[str]) -> Configuration:
    """Interpret the benchmark arguments using the launcher's command format."""
    mte2_type = "contiguous"
    if arguments and arguments[0] in MTE2_KINDS:
        if mode == "fix":
            raise ValueError("fix does not accept an MTE2 type")
        mte2_type = arguments.pop(0)

    counts = [positive_integer(value) for value in arguments]
    if mode in {"fix", "mte2"} and len(counts) > 1:
        raise ValueError(f"{mode} accepts at most one repetition count")
    if mode == "overlap" and len(counts) > 2:
        raise ValueError("overlap accepts at most two repetition counts")

    first = counts[0] if counts else 1000
    second = counts[1] if len(counts) == 2 else first
    if mode == "fix":
        return Configuration(first, "isolated FIX", "", 0, first)
    if mode == "mte2":
        return Configuration(first, "isolated MTE2", mte2_type, first, 0)
    # The benchmark sweep treats the FIX count as its base repetition count.
    return Configuration(second, "overlap", mte2_type, first, second)


def newest_profile(profiles_dir: Path) -> Path:
    profiles = []
    for path in profiles_dir.glob("PROF_*"):
        if not path.is_dir():
            continue
        try:
            profile_identity(path)
        except ValueError:
            continue
        profiles.append(path)
    if not profiles:
        raise FileNotFoundError(f"no valid PROF_* directory found in {profiles_dir}")
    # The third name component is msprof's creation timestamp. It is more
    # reliable than directory mtime, which can change when a profile is touched.
    return max(profiles, key=lambda path: int(profile_identity(path)[0]))


def profile_identity(profile: Path) -> tuple[str, str]:
    # PROF_000001_20260916142755379_IODKDAEMOCLMLEPA
    parts = profile.name.split("_", 3)
    if (
        len(parts) != 4
        or parts[0] != "PROF"
        or not parts[1].isdigit()
        or not parts[2].isdigit()
        or not parts[3]
    ):
        raise ValueError(f"unexpected profile directory name: {profile.name}")
    return parts[2], parts[3]


def read_profiler_metrics(profile: Path) -> dict[str, str]:
    summaries = list(profile.glob("mindstudio_profiler_output/op_summary_*.csv"))
    if not summaries:
        summaries = list(profile.rglob("op_summary_*.csv"))
    if not summaries:
        raise FileNotFoundError(f"no op_summary_*.csv found below {profile}")
    summary = max(summaries, key=lambda path: path.stat().st_mtime_ns)

    with summary.open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        missing = set(PROFILER_COLUMNS.values()) - set(reader.fieldnames or [])
        if missing:
            raise ValueError(
                f"{summary} is missing required columns: {', '.join(sorted(missing))}"
            )
        rows = list(reader)
    if not rows:
        raise ValueError(f"{summary} contains no operator rows")

    # A launcher can emit more than one row. Prefer this benchmark's kernel,
    # then the longest task rather than silently taking an arbitrary row.
    def row_rank(row: dict[str, str]) -> tuple[int, float]:
        name = f"{row.get('Op Name', '')} {row.get('OP Type', '')}".lower()
        is_benchmark = int("benchmark" in name or "mte2_fixpipe_contention" in name)
        try:
            duration = float(row["Task Duration(us)"])
        except (TypeError, ValueError):
            duration = -1.0
        return is_benchmark, duration

    row = max(rows, key=row_rank)
    metrics = {}
    for result_column, profiler_column in PROFILER_COLUMNS.items():
        value = (row.get(profiler_column) or "").strip()
        try:
            numeric_value = float(value)
        except ValueError as error:
            raise ValueError(
                f"invalid {profiler_column} value in {summary}: {value!r}"
            ) from error
        if not math.isfinite(numeric_value) or numeric_value < 0:
            raise ValueError(
                f"invalid {profiler_column} value in {summary}: {value!r}"
            )
        metrics[result_column] = value
    return metrics


def divide_metric(value: str, count: int) -> str:
    if count == 0 or not value.strip():
        return ""
    try:
        return f"{float(value) / count:.6f}"
    except ValueError as error:
        raise ValueError(f"invalid profiler metric: {value!r}") from error


def bandwidth_metric(duration: str, count: int) -> str:
    if count == 0 or not duration.strip():
        return ""
    try:
        duration_value = float(duration)
    except ValueError as error:
        raise ValueError(f"invalid profiler metric: {duration!r}") from error
    if not math.isfinite(duration_value) or duration_value <= 0:
        raise ValueError(f"duration must be positive: {duration!r}")
    # bytes / microsecond / 1000 is decimal GB/s.
    return f"{PAYLOAD_BYTES * count / duration_value / 1000:.6f}"


def add_derived_metrics(row: dict[str, object]) -> dict[str, object]:
    try:
        data_in_reps = int(row["Data-in reps"])
        data_out_reps = int(row["Data-out reps"])
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("invalid repetition counts in results row") from error

    row.update(
        {
            "MTE2 bandwidth (GB/s)": bandwidth_metric(
                str(row["MTE2 duration (us)"]), data_in_reps
            ),
            "FIX bandwidth (GB/s)": bandwidth_metric(
                str(row["FIX duration (us)"]), data_out_reps
            ),
            "Kernel duration per loop (us)": divide_metric(
                str(row["Kernel duration (us)"]), max(data_in_reps, data_out_reps)
            ),
        }
    )
    return row


def ensure_results_schema(results_file: Path) -> None:
    """Upgrade a results file created by the first version of this script."""
    if not results_file.exists() or results_file.stat().st_size == 0:
        return
    with results_file.open(newline="", encoding="utf-8") as source:
        reader = csv.DictReader(source)
        fieldnames = reader.fieldnames
        rows = list(reader)
    if fieldnames == RESULT_COLUMNS:
        return
    if fieldnames not in (BASE_RESULT_COLUMNS, OLD_RESULT_COLUMNS):
        raise ValueError(
            f"{results_file} has an unexpected header; refusing to mix schemas"
        )

    temporary_file = results_file.with_name(f".{results_file.name}.tmp")
    try:
        with temporary_file.open("w", newline="", encoding="utf-8") as destination:
            writer = csv.DictWriter(destination, fieldnames=RESULT_COLUMNS)
            writer.writeheader()
            for row in rows:
                for old_column in OLD_DERIVED_RESULT_COLUMNS:
                    row.pop(old_column, None)
                writer.writerow(add_derived_metrics(row))
        temporary_file.replace(results_file)
    finally:
        temporary_file.unlink(missing_ok=True)


def already_recorded(results_file: Path, profile_time: str, profile_id: str) -> bool:
    if not results_file.exists() or results_file.stat().st_size == 0:
        return False
    ensure_results_schema(results_file)
    with results_file.open(newline="", encoding="utf-8") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames != RESULT_COLUMNS:
            raise ValueError(
                f"{results_file} has an unexpected header; refusing to mix schemas"
            )
        return any(
            row["Profile time"] == profile_time and row["Profile ID"] == profile_id
            for row in reader
        )


def append_result(
    results_file: Path,
    profile_time: str,
    profile_id: str,
    configuration: Configuration,
    metrics: dict[str, str],
) -> None:
    results_file.parent.mkdir(parents=True, exist_ok=True)
    needs_header = not results_file.exists() or results_file.stat().st_size == 0
    row = add_derived_metrics(
        {
            "Profile time": profile_time,
            "Profile ID": profile_id,
            "Repetitions": configuration.repetitions,
            "Scenario": configuration.scenario,
            "MTE2 type": configuration.mte2_type,
            "Data-in reps": configuration.data_in_reps,
            "Data-out reps": configuration.data_out_reps,
            **metrics,
        }
    )
    with results_file.open("a", newline="", encoding="utf-8") as destination:
        writer = csv.DictWriter(destination, fieldnames=RESULT_COLUMNS)
        if needs_header:
            writer.writeheader()
        writer.writerow(row)
        destination.flush()


def remove_profile(profile: Path, profiles_dir: Path) -> None:
    resolved_profile = profile.resolve()
    resolved_parent = profiles_dir.resolve()
    if resolved_profile.parent != resolved_parent or not profile.name.startswith("PROF_"):
        raise ValueError(f"refusing to remove unsafe profile path: {profile}")
    shutil.rmtree(profile)


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Append the newest msprof op summary to a cumulative CSV."
    )
    parser.add_argument("mode", nargs="?", choices=("fix", "mte2", "overlap"))
    parser.add_argument("benchmark_args", nargs="*", help="arguments following the mode")
    parser.add_argument("--profiles-dir", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, default=Path("results.csv"))
    parser.add_argument(
        "--keep-profile",
        action="store_true",
        help="keep the processed PROF_* directory (useful while debugging)",
    )
    parser.add_argument(
        "--upgrade-only",
        action="store_true",
        help="add normalized columns to an existing results CSV, then exit",
    )
    return parser


def main() -> int:
    parser = build_argument_parser()
    args = parser.parse_args()
    try:
        if args.upgrade_only:
            if args.mode or args.benchmark_args:
                raise ValueError("--upgrade-only does not accept benchmark arguments")
            if not args.output.is_file():
                raise FileNotFoundError(f"results CSV not found: {args.output}")
            ensure_results_schema(args.output)
            print(f"Bandwidth columns are present in {args.output}.")
            return 0
        if args.mode is None:
            raise ValueError("a benchmark mode is required unless --upgrade-only is used")
        configuration = parse_configuration(args.mode, list(args.benchmark_args))
        profile = newest_profile(args.profiles_dir)
        profile_time, profile_id = profile_identity(profile)

        if already_recorded(args.output, profile_time, profile_id):
            print(f"Already recorded {profile.name}; skipping duplicate row.")
        else:
            metrics = read_profiler_metrics(profile)
            append_result(args.output, profile_time, profile_id, configuration, metrics)
            print(f"Appended {profile.name} to {args.output}.")

        if not args.keep_profile:
            remove_profile(profile, args.profiles_dir)
            print(f"Removed {profile}.")
    except (OSError, ValueError) as error:
        parser.exit(1, f"error: {error}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
