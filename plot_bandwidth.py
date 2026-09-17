#!/usr/bin/env python3
"""Plot per-core MTE2 and FIX bandwidth from benchmark results."""

import argparse
import csv
from collections import defaultdict
from pathlib import Path
from statistics import fmean


METRICS = (
    "MTE2 bandwidth per core (GB/s)",
    "FIX bandwidth per core (GB/s)",
)
MISSING_VALUE = "None"


def read_series(path):
    series = {metric: defaultdict(lambda: defaultdict(list)) for metric in METRICS}
    with path.open(newline="", encoding="utf-8") as source:
        reader = csv.DictReader(source)
        required = {"Cores", "Scenario", "MTE2 type", *METRICS}
        missing = required.difference(reader.fieldnames or [])
        if missing:
            raise ValueError(f"missing CSV columns: {', '.join(sorted(missing))}")

        for row in reader:
            key = (row["Scenario"], row["MTE2 type"])
            cores = int(row["Cores"])
            for metric in METRICS:
                if row[metric] not in ("", MISSING_VALUE):
                    series[metric][key][cores].append(float(row[metric]))
    return series


def label(key):
    scenario, mte2_type = key
    return scenario if mte2_type in ("", MISSING_VALUE) else f"{scenario}: {mte2_type}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("results.csv"))
    parser.add_argument(
        "--output", type=Path, default=Path("bandwidth_per_core.png")
    )
    args = parser.parse_args()

    try:
        import matplotlib.pyplot as plt
    except ModuleNotFoundError as error:
        parser.exit(1, "error: matplotlib is required (pip install matplotlib)\n")

    try:
        series = read_series(args.input)
    except (OSError, TypeError, ValueError) as error:
        parser.exit(1, f"error: {error}\n")

    keys = sorted({key for metric in METRICS for key in series[metric]})
    colors = {key: plt.get_cmap("tab10")(index % 10) for index, key in enumerate(keys)}
    core_counts = sorted(
        {cores for metric in METRICS for values in series[metric].values() for cores in values}
    )

    figure, axes = plt.subplots(1, 2, figsize=(15, 6), sharex=True)
    for axis, metric in zip(axes, METRICS):
        for key in keys:
            values = series[metric].get(key)
            if not values:
                continue
            x_values = sorted(values)
            y_values = [fmean(values[cores]) for cores in x_values]
            axis.plot(x_values, y_values, marker="o", color=colors[key], label=label(key))

        axis.set_title(metric)
        axis.set_xlabel("Cores")
        axis.set_ylabel(metric)
        axis.set_xticks(core_counts)
        axis.grid(True, alpha=0.3)
        axis.legend(fontsize="small")

    figure.tight_layout()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(args.output, dpi=150, bbox_inches="tight")
    print(f"Saved {args.output}")


if __name__ == "__main__":
    main()
