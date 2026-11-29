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

# Outlier thresholds — None means no limit on that dimension.
# A model is excluded from filtered plots if it exceeds ANY threshold.
OUTLIER_MAX_TICKTIME: float | None = 15.0
OUTLIER_MAX_STATES: int | None = 50
OUTLIER_MAX_TRANSITIONS: int | None = None
OUTLIER_MAX_VARIABLES: int | None = None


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


def filter_models(
    models: list[dict],
    max_ticktime: float | None,
    max_states: int | None,
    max_transitions: int | None,
    max_variables: int | None,
) -> tuple[np.ndarray, list[tuple[str, str]]]:
    """Return (boolean_mask, [(filename, reason), ...]) for models to exclude."""
    mask = np.ones(len(models), dtype=bool)
    excluded: list[tuple[str, str]] = []

    for i, m in enumerate(models):
        reasons: list[str] = []
        if max_ticktime is not None and m["avg_ticktime"] > max_ticktime:
            reasons.append(f"ticktime={m['avg_ticktime']:.0f}ms > {max_ticktime}")
        if max_states is not None and m["states"] > max_states:
            reasons.append(f"states={m['states']} > {max_states}")
        if max_transitions is not None and m["transitions"] > max_transitions:
            reasons.append(f"transitions={m['transitions']} > {max_transitions}")
        if max_variables is not None and m["variables"] > max_variables:
            reasons.append(f"variables={m['variables']} > {max_variables}")

        if reasons:
            mask[i] = False
            excluded.append((m["filename"], ", ".join(reasons)))

    return mask, excluded


def make_scatter_plot(
    models: list[dict],
    x_values: np.ndarray,
    y_values: np.ndarray,
    x_label: str,
    title_suffix: str = "",
    outlier_mask: np.ndarray | None = None,
    output_path: str = "",
) -> tuple[float, float]:
    """Create and save a single scatter plot. Returns (correlation, slope)."""
    fig, ax = plt.subplots(figsize=(8, 6), dpi=300)

    if outlier_mask is not None:
        plot_x = x_values[outlier_mask]
        plot_y = y_values[outlier_mask]
    else:
        plot_x = x_values
        plot_y = y_values

    ax.scatter(plot_x, plot_y, s=40, alpha=0.7)

    # Best-fit line & correlation (on full data for "all", inliers only for "filtered")
    if len(plot_y) >= 2:
        slope, intercept = np.polyfit(plot_x, plot_y, 1)
        x_range = np.linspace(plot_x.min(), plot_x.max(), 2)
        ax.plot(
            x_range,
            slope * x_range + intercept,
            "r--",
            alpha=0.6,
            linewidth=1.5,
        )
    else:
        slope = intercept = float("nan")

    corr = (
        float(np.corrcoef(plot_x, plot_y)[0, 1]) if len(plot_y) >= 2 else float("nan")
    )

    ax.set_xlabel(x_label)
    ax.set_ylabel("Average Ticktime (ms)")
    ax.set_title(f"Average Ticktime vs {x_label.title()} ({title_suffix})")
    ax.grid(True, axis="y", alpha=0.3)

    # Correlation badge in the top-right corner
    r_text = f"$r$ = {corr:.4f}" if not np.isnan(corr) else "N/A"
    ax.text(
        0.9,
        0.95,
        r_text,
        transform=ax.transAxes,
        fontsize=10,
        verticalalignment="top",
        horizontalalignment="right",
        bbox=dict(boxstyle="round,pad=0.4", facecolor="white", alpha=0.7),
    )

    fig.tight_layout()
    if output_path:
        fig.savefig(output_path)
    plt.close(fig)

    return corr, slope


if __name__ == "__main__":
    script_dir = os.path.dirname(os.path.abspath(__file__))
    base_dir = os.path.join(script_dir, "..")
    interpreter_dir = os.path.join(base_dir, "logs", "interpreter")

    models = load_interpreter_logs(interpreter_dir)

    print(f"Loaded {len(models)} models from {interpreter_dir}\n")

    # Threshold configuration summary
    active_limits: list[str] = []
    for name, val in [
        ("ticktime", OUTLIER_MAX_TICKTIME),
        ("states", OUTLIER_MAX_STATES),
        ("transitions", OUTLIER_MAX_TRANSITIONS),
        ("variables", OUTLIER_MAX_VARIABLES),
    ]:
        if val is not None:
            active_limits.append(f"{name} <= {val}")

    threshold_line = (
        ", ".join(active_limits) if active_limits else "None (no filtering)"
    )
    print(f"Outlier thresholds: {threshold_line}\n")

    outlier_mask_all, excluded = filter_models(
        models,
        OUTLIER_MAX_TICKTIME,
        OUTLIER_MAX_STATES,
        OUTLIER_MAX_TRANSITIONS,
        OUTLIER_MAX_VARIABLES,
    )
    if excluded:
        for fname, reasons in excluded:
            print(f"  Excluded {fname}: {reasons}")
    else:
        print("No outliers detected.\n")

    dims = [
        ("states", "Number of States"),
        ("transitions", "Number of Transitions"),
        ("variables", "Number of Variables"),
    ]

    y_vals = np.array([m["avg_ticktime"] for m in models])

    # ---- Correlation coefficients (terminal output) ----
    print("Correlation coefficients — ALL models:")
    corrs_all: dict[str, float] = {}
    for dim_key, x_label in dims:
        x_vals = np.array([m[dim_key] for m in models])
        r = float(np.corrcoef(x_vals, y_vals)[0, 1])
        corrs_all[dim_key] = r
        print(f"  vs {x_label}: {r:.4f}")

    print("\nCorrelation coefficients — FILTERED models:")
    for dim_key, x_label in dims:
        x_vals = np.array([m[dim_key] for m in models])
        x_filt = x_vals[outlier_mask_all]
        y_filt = y_vals[outlier_mask_all]
        r = float(np.corrcoef(x_filt, y_filt)[0, 1])
        print(f"  vs {x_label}: {r:.4f}")

    # ---- Scatter plots (two-pass per dimension) ----
    for dim_key, x_label in dims:
        x_vals = np.array([m[dim_key] for m in models])

        # 1. All data
        slope_all, _ = make_scatter_plot(
            models,
            x_vals,
            y_vals,
            x_label,
            title_suffix="all",
            outlier_mask=None,
            output_path=os.path.join(
                script_dir, f"ticktime_scatter_vs_{dim_key}_all.png"
            ),
        )

        # 2. Filtered data (or same as all if no threshold set)
        slope_filt, _ = make_scatter_plot(
            models,
            x_vals,
            y_vals,
            x_label,
            title_suffix="filtered",
            outlier_mask=outlier_mask_all,
            output_path=os.path.join(
                script_dir, f"ticktime_scatter_vs_{dim_key}_filtered.png"
            ),
        )

    print("\nSaved plots:")
    for dim_key, _ in dims:
        print(f"  ticktime_scatter_vs_{dim_key}_all.png")
        print(
            f"  ticktime_scatter_vs_{dim_key}_filtered.png"
            " (inlier-only — outliers excluded)"
        )
