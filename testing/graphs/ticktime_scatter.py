"""Scatter plot of average ticktime vs model properties.

Loads all interpreter logs, computes average ticktime per model, and produces
three scatter plots:
    - avg ticktime  vs  number of states
    - avg ticktime  vs  number of transitions
    - avg ticktime  vs  number of variables
"""

import json
import os
from pathlib import Path

import numpy as np

# Reuse the helper that unwraps log format and pulls telemetry.ticktime values
from log2graph import extract_ticktimes
from matplotlib import pyplot as plt


def load_interpreter_logs(log_dir: str) -> list[dict]:
    """Load all interpreter logs and return per-model summaries."""
    results: list[dict] = []

    for fname in sorted(Path(log_dir).glob("*.json")):
        with open(fname) as f:
            data = json.load(f)

        # Extract ticktime values (auto-unwraps {"outputs": [...], ...})
        ticktimes = np.array(extract_ticktimes(data))
        if len(ticktimes) == 0:
            continue

        model_info = data.get("model_info", {})
        if not model_info:
            continue

        results.append(
            {
                "filename": fname.stem,
                "avg_ticktime": float(np.mean(ticktimes)),
                "states": int(model_info.get("states", 0)),
                "transitions": int(model_info.get("transitions", 0)),
                "variables": int(model_info.get("variables", 0)),
            }
        )

    return results


def make_scatter_plot(
    models: list[dict],
    x_values: np.ndarray,
    y_values: np.ndarray,
    x_label: str,
    slope: float | None,
    intercept: float | None,
    output_path: str,
) -> None:
    """Create and save a single scatter plot."""
    fig, ax = plt.subplots(figsize=(8, 6), dpi=300)

    ax.scatter(x_values, y_values, s=40, alpha=0.7)

    if slope is not None and intercept is not None:
        x_range = np.linspace(x_values.min(), x_values.max(), 2)
        ax.plot(
            x_range,
            slope * x_range + intercept,
            "r--",
            alpha=0.6,
            linewidth=1.5,
        )

    ax.set_xlabel(x_label)
    ax.set_ylabel("Average Ticktime (ms)")
    ax.set_title(f"Average Ticktime vs {x_label.title()}")
    ax.grid(True, axis="y", alpha=0.3)

    fig.tight_layout()
    fig.savefig(output_path)
    plt.close(fig)


if __name__ == "__main__":
    script_dir = os.path.dirname(os.path.abspath(__file__))
    base_dir = os.path.join(script_dir, "..")
    interpreter_dir = os.path.join(base_dir, "logs", "interpreter")

    models = load_interpreter_logs(interpreter_dir)

    print(f"Loaded {len(models)} models from {interpreter_dir}\n")

    # Three scatter plots
    dims = [
        ("states", "Number of States"),
        ("transitions", "Number of Transitions"),
        ("variables", "Number of Variables"),
    ]

    y_vals = np.array([m["avg_ticktime"] for m in models])
    corrs: dict[str, float] = {}

    for dim_key, x_label in dims:
        x_vals = np.array([m[dim_key] for m in models])
        corrs[dim_key] = float(np.corrcoef(x_vals, y_vals)[0, 1])

    print("Correlation coefficients:")
    print("-" * 26)
    for dim_key, x_label in dims:
        col_width = max(len(x_label), len(f"vs {x_label.title()}:"))
        print(f"  vs {x_label.title():<{col_width}} : {corrs[dim_key]:.4f}")

    for dim_key, x_label in dims:
        x_vals = np.array([m[dim_key] for m in models])
        slope, intercept = np.polyfit(x_vals, y_vals, 1)
        out_path = os.path.join(script_dir, f"ticktime_scatter_vs_{dim_key}.png")
        make_scatter_plot(models, x_vals, y_vals, x_label, slope, intercept, out_path)
        print(f"\nSaved to {out_path}")
