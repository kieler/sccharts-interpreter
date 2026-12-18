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

# Reuse the helpers that unwrap log format and pull telemetry values
from log2graph import (
    FIG_HEIGHT,
    FIG_WIDTH,
    apply_paper_style,
    extract_active_states,
    extract_ticktimes,
    save_figure,
)
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
from scipy.stats import pearsonr
from scipy.stats import t as t_dist

# Outlier thresholds — None means no limit on that dimension.
# A model is excluded from filtered plots if it exceeds ANY threshold.
OUTLIER_MAX_TICKTIME: float | None = 100.0
OUTLIER_MAX_STATES: int | None = 100
OUTLIER_MAX_TRANSITIONS: int | None = None
OUTLIER_MAX_VARIABLES: int | None = None
OUTLIER_MAX_ACTIVESTATES: int | None = 400
SHOW_LINEAR_FIT: bool = True
SHOW_QUADRATIC_FIT: bool = False

Y_MARGIN_FACTOR: float = 0.05
# Per-tick zoom limits (None means auto-detected from full data range).
# When set, plots use all data points for fits but displays a tighter window.
ZOOM_X_MIN: float | None = -5
ZOOM_X_MAX: float | None = 180
ZOOM_Y_MIN: float | None = -0.1
ZOOM_Y_MAX: float | None = 4

# Explicitly exclude models from KiCo active states scatter plots
KI_CO_EXCLUDED_MODELS: set[str] = {""}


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


def _corr_with_p(x: np.ndarray, y: np.ndarray) -> tuple[float | float, float | float]:
    """Compute Pearson r and its two-tailed p-value.

    Returns (r, p) — both are NaN when < 2 valid points or data is constant.
    """
    if len(x) < 2 or len(y) < 2:
        return float("nan"), float("nan")
    r, p = pearsonr(x, y)
    # scipy can return r=1 with NaN p when variance is zero in one dimension
    if np.isnan(p):
        return r, float("nan")
    return float(r), float(p)


def _significance_stars(p: float | None) -> str:
    """Return significance stars for a p-value."""
    if p is None or np.isnan(p):
        return "ns"
    if p < 0.001:
        return "***"
    if p < 0.01:
        return "**"
    if p < 0.05:
        return "*"
    return "ns"


def _confidence_interval(
    x: np.ndarray, y: np.ndarray, conf: float = 0.95
) -> tuple[float | float, float | float]:
    """Compute confidence interval for Pearson correlation via Fisher z-transform.

    Returns (ci_low, ci_high) — both NaN when < 3 valid points or data is constant.
    """
    if len(x) < 3 or len(y) < 3:
        return float("nan"), float("nan")
    r, _ = pearsonr(x, y)
    if np.isnan(r):
        return r, float("nan")
    # Fisher z-transform
    z = np.arctanh(r)
    se = 1.0 / np.sqrt(len(x) - 3)
    z_crit = t_dist.ppf((1 + conf) / 2, df=len(x) - 2)
    ci_low = np.tanh(z - z_crit * se)
    ci_high = np.tanh(z + z_crit * se)
    return float(ci_low), float(ci_high)


def filter_models(
    models: list[dict],
    max_ticktime: float | None,
    max_states: int | None,
    max_transitions: int | None,
    max_variables: int | None,
    max_active_states: int | None = None,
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
        if (
            max_active_states is not None
            and m.get("avg_activeStates") is not None
            and m["avg_activeStates"] > max_active_states
        ):
            reasons.append(
                f"active_states={m['avg_activeStates']:.1f} > {max_active_states}"
            )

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
    title: str = "Average Ticktime of Interpreter",
    outlier_mask: np.ndarray | None = None,
    output_path: str = "",
    show_linear_fit: bool = SHOW_LINEAR_FIT,
    show_quadratic_fit: bool = SHOW_QUADRATIC_FIT,
) -> tuple[float, float]:
    """Create and save a single scatter plot. Returns (correlation, slope)."""
    fig, ax = plt.subplots(figsize=(FIG_WIDTH, FIG_HEIGHT), dpi=300)

    if outlier_mask is not None:
        plot_x = x_values[outlier_mask]
        plot_y = y_values[outlier_mask]
    else:
        plot_x = x_values
        plot_y = y_values

    ax.scatter(plot_x, plot_y, s=40, alpha=0.7)

    # Best-fit lines & correlation (on full data for "all", inliers only for "filtered")
    r2_quad = float("nan")
    slope = intercept = float("nan")
    if len(plot_y) >= 2 and show_linear_fit:
        slope, intercept = np.polyfit(plot_x, plot_y, 1)
        x_range = np.linspace(plot_x.min(), plot_x.max(), 2)
        ax.plot(
            x_range,
            slope * x_range + intercept,
            "r--",
            alpha=0.6,
            linewidth=1.5,
            label="Linear fit",
        )

    if show_quadratic_fit and len(plot_y) >= 3:
        coeffs = np.polyfit(plot_x, plot_y, 2)
        p_quad = np.poly1d(coeffs)
        x_range_q = np.linspace(plot_x.min(), plot_x.max(), 300)
        ax.plot(
            x_range_q,
            p_quad(x_range_q),
            "b:",
            alpha=0.55,
            linewidth=1.2,
            label="Quadratic fit",
        )

        ss_tot = np.sum((plot_y - np.mean(plot_y)) ** 2)
        ss_res = np.sum((plot_y - p_quad(plot_x)) ** 2)
        r2_quad = (1 - ss_res / ss_tot) if ss_tot > 0 else float("nan")

    corr = (
        float(np.corrcoef(plot_x, plot_y)[0, 1]) if len(plot_y) >= 2 else float("nan")
    )
    n_pts = len(plot_y)

    ax.set_xlabel(x_label)
    ax.set_ylabel("Average Ticktime (ms)")
    ax.set_title(f"{title} ({title_suffix})" if title_suffix else title)
    ax.grid(True, axis="y", alpha=0.3)

    # Correlation badge in the top-right corner (r, sample size, confidence interval)
    if not np.isnan(corr) and n_pts >= 2:
        r_val, p_val = _corr_with_p(plot_x, plot_y)
        ci_low, ci_high = _confidence_interval(plot_x, plot_y)
        ci_text = (
            (f"95% CI = [{ci_low:.3f}, {ci_high:.3f}]")
            if not np.isnan(ci_low)
            else "CI = N/A"
        )
        badge_lines = [
            f"$n$ = {n_pts}",
            f"$r$ = {r_val:.4f}" if show_linear_fit else "",
        ]
        if show_linear_fit:
            badge_lines.append(ci_text)
    elif not np.isnan(corr):
        if show_linear_fit:
            badge_lines = [f"$n$ = {n_pts}", f"$r$ = {corr:.4f}"]
        else:
            badge_lines = [f"$n$ = {n_pts}", "$r$ = N/A"]
    else:
        badge_lines = ["Correlation: N/A", "N/A"]

    # Compute "without max-point" to show fragility
    r_without_max = None
    ci_low_negmax = ci_high_negmax = None
    if show_linear_fit and n_pts >= 3 and not np.isnan(corr):
        max_idx = np.argmax(plot_x)
        alt_mask = np.ones(len(plot_x), dtype=bool)
        alt_mask[max_idx] = False
        x_alt = plot_x[alt_mask]
        y_alt = plot_y[alt_mask]
        if len(x_alt) >= 2:
            r_alt, _ = _corr_with_p(x_alt, y_alt)
            r_without_max = r_alt
            ci_low_negmax, ci_high_negmax = _confidence_interval(x_alt, y_alt)

    negmax_ci_text = ""
    if show_linear_fit and r_without_max is not None and not np.isnan(ci_low_negmax):
        negmax_ci_text = f"$r_{{\\neg \\max}}$ = {r_without_max:.4f} [95% CI = [{ci_low_negmax:.3f}, {ci_high_negmax:.3f}]]"
    elif show_linear_fit and r_without_max is not None:
        negmax_ci_text = f"$r_{{\\neg \\max}}$ = {r_without_max:.4f}"

    if show_linear_fit:
        badge_lines.append(negmax_ci_text if negmax_ci_text else "—")

    # Quadratic fit R² (degree 2)
    if show_quadratic_fit and n_pts >= 3 and not np.isnan(r2_quad):
        badge_lines.append(f"Quadratic $R^2$ = {r2_quad:.4f}")

    badge_text = "\n".join(badge_lines)
    ax.text(
        0.9,
        0.95,
        badge_text,
        transform=ax.transAxes,
        fontsize=12,
        verticalalignment="top",
        horizontalalignment="right",
        bbox=dict(boxstyle="round,pad=0.4", facecolor="white", alpha=0.7),
    )

    # Legend for fit lines (only if fits were drawn)
    lines = [
        l
        for l in ax.get_lines()
        if l.get_label().startswith(("Linear fit", "Quadratic fit"))
    ]
    labels = [l.get_label() for l in lines]
    if len(lines) >= 1:
        ax.legend(handles=lines, labels=labels, fontsize=12, loc="lower right")

    fig.tight_layout()
    if output_path:
        save_figure(fig, output_path)
    plt.close(fig)

    return corr, slope


def plot_per_tick_scatter(
    log_path: str,
    output_path: str = "",
    show_linear_fit: bool = SHOW_LINEAR_FIT,
    show_quadratic_fit: bool = SHOW_QUADRATIC_FIT,
) -> tuple[float, float]:
    """Scatter plot of each tick's activeStates vs ticktime for a single run.

    Returns (correlation, slope) of the best-fit line, or (nan, nan) if < 2 points.
    """
    with open(log_path) as f:
        data = json.load(f)

    entries = data.get("outputs", data)
    active_states = extract_active_states(entries)
    ticktimes = extract_ticktimes(entries)

    # Both arrays are guaranteed same length now; drop NaN rows
    mask = ~np.isnan(active_states) & ~np.isnan(ticktimes)
    x = active_states[mask]
    y = ticktimes[mask]

    if len(x) == 0:
        print(f"  Warning: no valid data in {log_path}")
        return float("nan"), float("nan")

    fig, ax = plt.subplots(figsize=(FIG_WIDTH, FIG_HEIGHT), dpi=300)
    ax.scatter(x, y, s=15, alpha=0.3, edgecolors="none")

    if len(y) >= 2:
        slope = intercept = float("nan")
        r2_quad = float("nan")
        if show_linear_fit:
            slope, intercept = np.polyfit(x, y, 1)
            x_range = np.linspace(x.min(), x.max(), 2)
            ax.plot(
                x_range,
                slope * x_range + intercept,
                "r--",
                alpha=0.6,
                linewidth=1.5,
                label="Linear fit",
            )

        if show_quadratic_fit and len(y) >= 3:
            ss_tot = np.sum((y - np.mean(y)) ** 2)
            coeffs = np.polyfit(x, y, 2)
            p_quad = np.poly1d(coeffs)
            x_range_q = np.linspace(x.min(), x.max(), 300)
            ax.plot(
                x_range_q,
                p_quad(x_range_q),
                "b:",
                alpha=0.55,
                linewidth=1.2,
                label="Quadratic fit",
            )

            ss_res = np.sum((y - p_quad(x)) ** 2)
            r2_quad = (1 - ss_res / ss_tot) if ss_tot > 0 else float("nan")

    corr = float(np.corrcoef(x, y)[0, 1]) if len(y) >= 2 else float("nan")

    ax.set_xlabel("Active States")
    ax.set_ylabel("Ticktime (ms)")
    ax.set_title(f"Per-Tick Ticktime of Interpreter ({Path(log_path).stem})")
    ax.grid(True, alpha=0.3)

    # Build badge text with R² values
    n_pts = len(y)
    r_text_lines: list[str] = []
    if not np.isnan(corr) and show_linear_fit:
        r_text_lines.append(f"$r$ = {corr:.4f}")

    # Quadratic fit R² (degree 2)
    if show_quadratic_fit and n_pts >= 3 and not np.isnan(r2_quad):
        r_text_lines.append(f"Quadratic $R^2$ = {r2_quad:.4f}")

    r_text = "\n".join(r_text_lines)
    ax.text(
        0.95,
        0.05,
        r_text,
        transform=ax.transAxes,
        fontsize=10,
        verticalalignment="bottom",
        horizontalalignment="right",
        bbox=dict(boxstyle="round,pad=0.4", facecolor="white", alpha=0.7),
    )

    # Legend for fit lines + sample size
    lines = [
        l
        for l in ax.get_lines()
        if l.get_label().startswith(("Linear fit", "Quadratic fit"))
    ]
    labels = [l.get_label() for l in lines]
    n_line = Line2D([], [], linestyle="", marker="", color="white", alpha=0)
    labels.append(f"$n$ = {n_pts}")
    lines.append(n_line)
    ax.legend(handles=lines, labels=labels, fontsize=8, loc="lower right")

    fig.tight_layout()
    if output_path:
        save_figure(fig, output_path)
    plt.close(fig)

    return corr, slope


def load_active_states_data(log_dir: str) -> tuple[list[dict], list[dict]]:
    """Load all interpreter logs and return per-model summaries for v2/v3.

    Returns two lists of model dicts:
      - models_v2: with 'avg_activeStates' (x-axis for v2)
      - models_v3: with 'max_activeStates' (x-axis for v3)
    Both include 'avg_ticktime', 'states', 'transitions', 'variables'.
    """
    models_v2: list[dict] = []
    models_v3: list[dict] = []

    for fname in sorted(Path(log_dir).glob("*.json")):
        with open(fname) as f:
            data = json.load(f)

        entries = data.get("outputs", data)
        active_states = extract_active_states(entries)
        ticktimes = extract_ticktimes(entries)

        if len(ticktimes) == 0:
            continue

        model_info = data.get("model_info", {})

        models_v2.append(
            {
                "filename": fname.stem,
                "avg_ticktime": float(np.mean(ticktimes)),
                "avg_activeStates": float(np.mean(active_states))
                if len(active_states) > 0
                else 0.0,
                "states": int(model_info.get("states", 0)),
                "transitions": int(model_info.get("transitions", 0)),
                "variables": int(model_info.get("variables", 0)),
            }
        )

        models_v3.append(
            {
                "filename": fname.stem,
                "avg_ticktime": float(np.mean(ticktimes)),
                "max_activeStates": float(np.max(active_states))
                if len(active_states) > 0
                else 0.0,
                "states": int(model_info.get("states", 0)),
                "transitions": int(model_info.get("transitions", 0)),
                "variables": int(model_info.get("variables", 0)),
            }
        )

    return models_v2, models_v3


def load_kico_active_states_data(
    interpreter_dir: str, kico_dir: str
) -> tuple[list[dict], list[dict], list[str], list[tuple[str, str]], list[str]]:
    """Load kico logs paired with interpreter logs for active states scatter plots.

    For each kico log, finds the matching interpreter log (same stem).
    Extracts ticktimes from the kico log and avg/max activeStates from
    the interpreter log's per-tick telemetry.

    Returns five items:
      - models_kico_v2: with 'avg_activeStates' (x-axis)
      - models_kico_v3: with 'max_activeStates' (x-axis)
      - unpaired_files: filenames that exist in only one directory
      - mismatched_models: paired files where model info differs significantly
        (e.g. compiled vs. original — same name but different state structures)
      - kico_excluded_names: stems explicitly listed in KI_CO_EXCLUDED_MODELS
        (shown on 'all' plot, hidden from 'filtered' plot only)
    Both models lists include 'kico_avg_ticktime', 'states', 'transitions', 'variables'.
    """
    kico_files = sorted(Path(kico_dir).glob("*.json"))

    interp_by_name: dict[str, Path] = {}
    for fname in Path(interpreter_dir).glob("*.json"):
        interp_by_name[fname.stem] = fname

    models_v2: list[dict] = []
    models_v3: list[dict] = []
    unpaired_files: list[str] = []
    mismatched_models: list[tuple[str, str]] = []
    kico_excluded_names: list[str] = []

    for kico_fname in kico_files:
        if kico_fname.stem in KI_CO_EXCLUDED_MODELS:
            kico_excluded_names.append(kico_fname.stem)

        interp_path = interp_by_name.get(kico_fname.stem)
        if interp_path is None:
            unpaired_files.append(f"{kico_fname.stem} (kico only)")
            continue

        with open(interp_path) as f:
            interp_data = json.load(f)

        with open(kico_fname) as f:
            kico_data = json.load(f)

        interp_model_info = interp_data.get("model_info", {})
        kico_model_info = kico_data.get("model_info", {})

        # Check for mismatched model structures (same name but fundamentally different)
        interp_states = int(interp_model_info.get("states", 0))
        interp_transitions = int(interp_model_info.get("transitions", 0))
        kico_states = int(kico_model_info.get("states", 0))
        kico_transitions = int(kico_model_info.get("transitions", 0))

        mismatches: list[str] = []
        if interp_states > 0 and kico_states > 0:
            ratio_s = max(interp_states, kico_states) / min(interp_states, kico_states)
            if ratio_s > 2 or (kico_states - interp_states) > 10:
                mismatches.append(f"states: interp={interp_states}, kico={kico_states}")

        if interp_transitions > 0 and kico_transitions > 0:
            ratio_t = max(interp_transitions, kico_transitions) / min(
                interp_transitions, kico_transitions
            )
            if ratio_t > 2 or (kico_transitions - interp_transitions) > 10:
                mismatches.append(
                    f"transitions: interp={interp_transitions}, kico={kico_transitions}"
                )

        if mismatches:
            mismatched_models.append((kico_fname.stem, "; ".join(mismatches)))
            continue

        # Extract ticktimes from kico log
        kico_entries = kico_data.get("outputs", kico_data)
        kico_ticktimes = np.array(extract_ticktimes(kico_entries))
        if len(kico_ticktimes) == 0:
            unpaired_files.append(f"{kico_fname.stem} (no ticktime data in kico)")
            continue

        # Extract activeStates from interpreter log
        interp_entries = interp_data.get("outputs", interp_data)
        interp_active_states = np.array(extract_active_states(interp_entries))

        tick_mean = float(np.mean(kico_ticktimes))
        models_v2.append(
            {
                "filename": kico_fname.stem,
                "avg_ticktime": tick_mean,
                "kico_avg_ticktime": tick_mean,
                "avg_activeStates": float(np.mean(interp_active_states))
                if len(interp_active_states) > 0
                else 0.0,
                "states": interp_states,
                "transitions": interp_transitions,
                "variables": int(interp_model_info.get("variables", 0)),
            }
        )

        models_v3.append(
            {
                "filename": kico_fname.stem,
                "avg_ticktime": tick_mean,
                "kico_avg_ticktime": tick_mean,
                "max_activeStates": float(np.max(interp_active_states))
                if len(interp_active_states) > 0
                else 0.0,
                "states": interp_states,
                "transitions": interp_transitions,
                "variables": int(interp_model_info.get("variables", 0)),
            }
        )

    # Report files that exist only in interpreter (no kico counterpart)
    for stem in sorted(interp_by_name):
        if stem not in {f.stem for f in kico_files}:
            unpaired_files.append(f"{stem} (interpreter only)")

    return models_v2, models_v3, unpaired_files, mismatched_models, kico_excluded_names


if __name__ == "__main__":
    apply_paper_style()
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
        r, p = _corr_with_p(x_vals, y_vals)
        corrs_all[dim_key] = r if not np.isnan(r) else "N/A"
        print(f"  vs {x_label}: r={r:.4f}, n={len(x_vals)}")
        # without max-point
        if len(x_vals) >= 3:
            max_idx = np.argmax(x_vals)
            x_alt = np.delete(x_vals, max_idx)
            y_alt = np.delete(y_vals, max_idx)
            r_alt, _ = _corr_with_p(x_alt, y_alt)
            print(f"    (without max-point: r={r_alt:.4f})")

    print("\nCorrelation coefficients — FILTERED models:")
    for dim_key, x_label in dims:
        x_vals = np.array([m[dim_key] for m in models])
        x_filt = x_vals[outlier_mask_all]
        y_filt = y_vals[outlier_mask_all]
        r, p = _corr_with_p(x_filt, y_filt)
        print(f"  vs {x_label}: r={r:.4f}, n={len(x_filt)}")
        if len(x_filt) >= 3:
            max_idx = np.argmax(x_filt)
            x_alt = np.delete(x_filt, max_idx)
            y_alt = np.delete(y_filt, max_idx)
            r_alt, _ = _corr_with_p(x_alt, y_alt)
            print(f"    (without max-point: r={r_alt:.4f})")

    # ---- Scatter plots (two-pass per dimension) ----
    for dim_key, x_label in dims:
        x_vals = np.array([m[dim_key] for m in models])

        # 1. All data
        slope_all, _ = make_scatter_plot(
            models,
            x_vals,
            y_vals,
            x_label,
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

    print("\nSaved plots (in png/ and pdf/):")
    for dim_key, _ in dims:
        print(f"  ticktime_scatter_vs_{dim_key}_all")
        print(
            f"  ticktime_scatter_vs_{dim_key}_filtered"
            " (inlier-only — outliers excluded)"
        )

    # ── Active States Scatter Plots (V2 & V3) ───────────────────────
    print("\nActive States — Summary:")

    models_v2, models_v3 = load_active_states_data(interpreter_dir)
    if not models_v2:
        print("  No active states data found in interpreter logs.")
    else:
        print(f"  Loaded {len(models_v2)} models with active states data.\n")

        outlier_mask2, excluded2 = filter_models(
            models_v2,
            OUTLIER_MAX_TICKTIME,
            OUTLIER_MAX_STATES,
            OUTLIER_MAX_TRANSITIONS,
            OUTLIER_MAX_VARIABLES,
            OUTLIER_MAX_ACTIVESTATES,
        )
        if excluded2:
            for fname, reasons in excluded2:
                print(f"  Excluded {fname}: {reasons}")
        else:
            print("  No outliers detected.\n")

        outlier_mask3, excluded3 = filter_models(
            models_v3,
            OUTLIER_MAX_TICKTIME,
            OUTLIER_MAX_STATES,
            OUTLIER_MAX_TRANSITIONS,
            OUTLIER_MAX_VARIABLES,
            OUTLIER_MAX_ACTIVESTATES,
        )

        # V2: avg activeStates vs avg ticktime
        x_v2 = np.array([m["avg_activeStates"] for m in models_v2])
        y_v2 = np.array([m["avg_ticktime"] for m in models_v2])

        print("V2 — Average Active States / Average Ticktime:")
        if len(models_v2) >= 2:
            r_all, p_all = _corr_with_p(x_v2, y_v2)
            print(f"  Correlation (all): r={r_all:.4f}, n={len(x_v2)}")
            if len(x_v2) >= 3:
                max_idx = np.argmax(x_v2)
                x_alt = np.delete(x_v2, max_idx)
                y_alt = np.delete(y_v2, max_idx)
                r_alt, _ = _corr_with_p(x_alt, y_alt)
                print(f"    (without max-point: r={r_alt:.4f})")

            x_filt = x_v2[outlier_mask2]
            y_filt = y_v2[outlier_mask2]
            r_filt, p_filt = (
                _corr_with_p(x_filt, y_filt)
                if len(x_filt) >= 2
                else (float("nan"), None)
            )
            print(f"  Correlation (filtered): r={r_filt:.4f}, n={len(x_filt)}")
            if len(x_filt) >= 3:
                max_idx = np.argmax(x_filt)
                x_alt = np.delete(x_filt, max_idx)
                y_alt = np.delete(y_filt, max_idx)
                r_alt, _ = _corr_with_p(x_alt, y_alt)
                print(f"    (without max-point: r={r_alt:.4f})")

        make_scatter_plot(
            models_v2,
            x_v2,
            y_v2,
            "Average Active States",
            outlier_mask=None,
            output_path=os.path.join(
                script_dir, "ticktime_scatter_vs_avg_active_states_all.png"
            ),
        )
        make_scatter_plot(
            models_v2,
            x_v2,
            y_v2,
            "Average Active States",
            title_suffix="filtered",
            outlier_mask=outlier_mask2,
            output_path=os.path.join(
                script_dir, "ticktime_scatter_vs_avg_active_states_filtered.png"
            ),
        )

        # V3: max activeStates vs avg ticktime
        x_v3 = np.array([m["max_activeStates"] for m in models_v3])
        y_v3 = np.array([m["avg_ticktime"] for m in models_v3])

        print("\nV3 — Max Active States / Average Ticktime:")
        if len(models_v3) >= 2:
            r_all, p_all = _corr_with_p(x_v3, y_v3)
            print(f"  Correlation (all): r={r_all:.4f}, n={len(x_v3)}")
            if len(x_v3) >= 3:
                max_idx = np.argmax(x_v3)
                x_alt = np.delete(x_v3, max_idx)
                y_alt = np.delete(y_v3, max_idx)
                r_alt, _ = _corr_with_p(x_alt, y_alt)
                print(f"    (without max-point: r={r_alt:.4f})")

            x_filt = x_v3[outlier_mask3]
            y_filt = y_v3[outlier_mask3]
            r_filt, p_filt = (
                _corr_with_p(x_filt, y_filt)
                if len(x_filt) >= 2
                else (float("nan"), None)
            )
            print(f"  Correlation (filtered): r={r_filt:.4f}, n={len(x_filt)}")
            if len(x_filt) >= 3:
                max_idx = np.argmax(x_filt)
                x_alt = np.delete(x_filt, max_idx)
                y_alt = np.delete(y_filt, max_idx)
                r_alt, _ = _corr_with_p(x_alt, y_alt)
                print(f"    (without max-point: r={r_alt:.4f})")

        make_scatter_plot(
            models_v3,
            x_v3,
            y_v3,
            "Max Active States",
            outlier_mask=None,
            output_path=os.path.join(
                script_dir, "ticktime_scatter_vs_max_active_states_all.png"
            ),
        )
        make_scatter_plot(
            models_v3,
            x_v3,
            y_v3,
            "Max Active States",
            title_suffix="filtered",
            outlier_mask=outlier_mask3,
            output_path=os.path.join(
                script_dir, "ticktime_scatter_vs_max_active_states_filtered.png"
            ),
        )

        print("\nSaved active states plots (in png/ and pdf/):")
        print("  ticktime_scatter_vs_avg_active_states_all")
        print("  ticktime_scatter_vs_avg_active_states_filtered")
        print("  ticktime_scatter_vs_max_active_states_all")
        print("  ticktime_scatter_vs_max_active_states_filtered")

    # ── KiCo Active States Scatter Plots (avg & max from interpreter) ──
    print("\nKiCo Active States — Summary:")

    kico_dir = os.path.join(base_dir, "logs", "kico")
    (
        models_kico_v2,
        models_kico_v3,
        unpaired_files,
        mismatched_models,
        kico_excluded_names,
    ) = load_kico_active_states_data(interpreter_dir, kico_dir)

    excluded_reasons: list[str] = []
    if unpaired_files:
        for f in unpaired_files:
            print(f"  Excluded (unpaired): {f}")
        excluded_reasons.append(
            f"{len(unpaired_files)} file(s) — only one directory has data"
        )
    if mismatched_models:
        for stem, reason in mismatched_models:
            print(f"  Excluded (mismatched model): {stem} — {reason}")
        excluded_reasons.append(
            f"{len(mismatched_models)} pair(s) — different model structures (compiled vs. original)"
        )
    if kico_excluded_names:
        for name in kico_excluded_names:
            print(f"  Hidden from filtered plot only: {name}")

    if not models_kico_v2 and (unpaired_files or mismatched_models):
        print("\n  No valid paired data for KiCo active states scatter plots.")
        print("  Reason:", ", ".join(excluded_reasons))
    elif not models_kico_v2:
        print(
            "  No paired interpreter/kico log data found in logs/interpreter + logs/kico."
        )
    else:
        print(
            f"  Loaded {len(models_kico_v2)} paired models with kico ticktime + interpreter active states.\n"
        )

        if excluded_reasons:
            print(f"  Excluded from scatter plots: {'; '.join(excluded_reasons)}")
            print()

        outlier_mask_k2, excluded_k2 = filter_models(
            models_kico_v2,
            OUTLIER_MAX_TICKTIME,
            OUTLIER_MAX_STATES,
            OUTLIER_MAX_TRANSITIONS,
            OUTLIER_MAX_VARIABLES,
            OUTLIER_MAX_ACTIVESTATES,
        )
        if excluded_k2:
            for fname, reasons in excluded_k2:
                print(f"  Excluded {fname}: {reasons}")
        else:
            print("  No outliers detected.\n")

        outlier_mask_k3, excluded_k3 = filter_models(
            models_kico_v3,
            OUTLIER_MAX_TICKTIME,
            OUTLIER_MAX_STATES,
            OUTLIER_MAX_TRANSITIONS,
            OUTLIER_MAX_VARIABLES,
            OUTLIER_MAX_ACTIVESTATES,
        )

        # Apply KI_CO_EXCLUDED_MODELS only to filtered plots (not 'all')
        excluded_kico_set = set(KI_CO_EXCLUDED_MODELS)
        filt_mask_k2 = outlier_mask_k2.copy() if excluded_kico_set else outlier_mask_k2
        if excluded_kico_set:
            for i, m in enumerate(models_kico_v2):
                if m["filename"] in excluded_kico_set and filt_mask_k2[i]:
                    filt_mask_k2[i] = False

        filt_mask_k3 = outlier_mask_k3.copy() if excluded_kico_set else outlier_mask_k3
        if excluded_kico_set:
            for i, m in enumerate(models_kico_v3):
                if m["filename"] in excluded_kico_set and filt_mask_k3[i]:
                    filt_mask_k3[i] = False

        # Kico V2: avg activeStates (from interpreter) vs kico avg ticktime
        x_k2 = np.array([m["avg_activeStates"] for m in models_kico_v2])
        y_k2 = np.array([m["kico_avg_ticktime"] for m in models_kico_v2])

        print("KiCo V2 — Average Active States (interpreter) / KiCo Ticktime:")
        if len(models_kico_v2) >= 2:
            r_all, p_all = _corr_with_p(x_k2, y_k2)
            print(f"  Correlation (all): r={r_all:.4f}, n={len(x_k2)}")
            if len(x_k2) >= 3:
                max_idx = np.argmax(x_k2)
                x_alt = np.delete(x_k2, max_idx)
                y_alt = np.delete(y_k2, max_idx)
                r_alt, _ = _corr_with_p(x_alt, y_alt)
                print(f"    (without max-point: r={r_alt:.4f})")

            x_filt = x_k2[outlier_mask_k2]
            y_filt = y_k2[outlier_mask_k2]
            r_filt, p_filt = (
                _corr_with_p(x_filt, y_filt)
                if len(x_filt) >= 2
                else (float("nan"), None)
            )
            print(f"  Correlation (filtered): r={r_filt:.4f}, n={len(x_filt)}")
            if len(x_filt) >= 3:
                max_idx = np.argmax(x_filt)
                x_alt = np.delete(x_filt, max_idx)
                y_alt = np.delete(y_filt, max_idx)
                r_alt, _ = _corr_with_p(x_alt, y_alt)
                print(f"    (without max-point: r={r_alt:.4f})")

        make_scatter_plot(
            models_kico_v2,
            x_k2,
            y_k2,
            "Average Active States",
            title="Average Ticktime of KiCo",
            outlier_mask=None,
            output_path=os.path.join(
                script_dir, "ticktime_scatter_vs_avg_active_states_all_kico.png"
            ),
        )
        make_scatter_plot(
            models_kico_v2,
            x_k2,
            y_k2,
            "Average Active States",
            title="Average Ticktime of KiCo",
            title_suffix="filtered",
            outlier_mask=filt_mask_k2,
            output_path=os.path.join(
                script_dir, "ticktime_scatter_vs_avg_active_states_filtered_kico.png"
            ),
        )

        # Kico V3: max activeStates (from interpreter) vs kico avg ticktime
        x_k3 = np.array([m["max_activeStates"] for m in models_kico_v3])
        y_k3 = np.array([m["kico_avg_ticktime"] for m in models_kico_v3])

        print("\nKiCo V3 — Max Active States (interpreter) / KiCo Ticktime:")
        if len(models_kico_v3) >= 2:
            r_all, p_all = _corr_with_p(x_k3, y_k3)
            print(f"  Correlation (all): r={r_all:.4f}, n={len(x_k3)}")
            if len(x_k3) >= 3:
                max_idx = np.argmax(x_k3)
                x_alt = np.delete(x_k3, max_idx)
                y_alt = np.delete(y_k3, max_idx)
                r_alt, _ = _corr_with_p(x_alt, y_alt)
                print(f"    (without max-point: r={r_alt:.4f})")

            x_filt = x_k3[filt_mask_k3]
            y_filt = y_k3[filt_mask_k3]
            r_filt, p_filt = (
                _corr_with_p(x_filt, y_filt)
                if len(x_filt) >= 2
                else (float("nan"), None)
            )
            print(f"  Correlation (filtered): r={r_filt:.4f}, n={len(x_filt)}")
            if len(x_filt) >= 3:
                max_idx = np.argmax(x_filt)
                x_alt = np.delete(x_filt, max_idx)
                y_alt = np.delete(y_filt, max_idx)
                r_alt, _ = _corr_with_p(x_alt, y_alt)
                print(f"    (without max-point: r={r_alt:.4f})")

        make_scatter_plot(
            models_kico_v3,
            x_k3,
            y_k3,
            "Max Active States",
            title="Average Ticktime of KiCo",
            outlier_mask=None,
            output_path=os.path.join(
                script_dir, "ticktime_scatter_vs_max_active_states_all_kico.png"
            ),
        )
        make_scatter_plot(
            models_kico_v3,
            x_k3,
            y_k3,
            "Max Active States",
            title="Average Ticktime of KiCo",
            title_suffix="filtered",
            outlier_mask=filt_mask_k3,
            output_path=os.path.join(
                script_dir, "ticktime_scatter_vs_max_active_states_filtered_kico.png"
            ),
        )

        print("\nSaved KiCo active states plots (in png/ and pdf/):")
        print("  ticktime_scatter_vs_avg_active_states_all_kico")
        print("  ticktime_scatter_vs_avg_active_states_filtered_kico")
        print("  ticktime_scatter_vs_max_active_states_all_kico")
        print("  ticktime_scatter_vs_max_active_states_filtered_kico")

        # ── KiCo Ticktime vs Number of States ─────────────────────────
        print("\nKiCo States — Number of States (interpreter) / KiCo Ticktime:")

        # Same paired model set as the KiCo active states plots; states come
        # from the interpreter's model_info (the kico logs' own model_info is
        # absent for some compiled models).  Active-states filtering is NOT
        # applied here — that dimension is not an axis on this plot.
        x_ks = np.array([m["states"] for m in models_kico_v2])
        y_ks = np.array([m["kico_avg_ticktime"] for m in models_kico_v2])

        outlier_mask_ks, excluded_ks = filter_models(
            models_kico_v2,
            OUTLIER_MAX_TICKTIME,
            OUTLIER_MAX_STATES,
            OUTLIER_MAX_TRANSITIONS,
            OUTLIER_MAX_VARIABLES,
        )
        if excluded_ks:
            for fname, reasons in excluded_ks:
                print(f"  Excluded {fname}: {reasons}")

        if len(models_kico_v2) >= 2:
            r_all, p_all = _corr_with_p(x_ks, y_ks)
            print(f"  Correlation (all): r={r_all:.4f}, n={len(x_ks)}")
            if len(x_ks) >= 3:
                max_idx = np.argmax(x_ks)
                x_alt = np.delete(x_ks, max_idx)
                y_alt = np.delete(y_ks, max_idx)
                r_alt, _ = _corr_with_p(x_alt, y_alt)
                print(f"    (without max-point: r={r_alt:.4f})")

            x_filt = x_ks[outlier_mask_ks]
            y_filt = y_ks[outlier_mask_ks]
            r_filt, p_filt = (
                _corr_with_p(x_filt, y_filt)
                if len(x_filt) >= 2
                else (float("nan"), None)
            )
            print(f"  Correlation (filtered): r={r_filt:.4f}, n={len(x_filt)}")
            if len(x_filt) >= 3:
                max_idx = np.argmax(x_filt)
                x_alt = np.delete(x_filt, max_idx)
                y_alt = np.delete(y_filt, max_idx)
                r_alt, _ = _corr_with_p(x_alt, y_alt)
                print(f"    (without max-point: r={r_alt:.4f})")

        # Apply KI_CO_EXCLUDED_MODELS only to filtered plots (not 'all')
        filt_mask_ks = outlier_mask_ks.copy() if excluded_kico_set else outlier_mask_ks
        if excluded_kico_set:
            for i, m in enumerate(models_kico_v2):
                if m["filename"] in excluded_kico_set and filt_mask_ks[i]:
                    filt_mask_ks[i] = False

        make_scatter_plot(
            models_kico_v2,
            x_ks,
            y_ks,
            "Number of States",
            title="Average Ticktime of KiCo",
            outlier_mask=None,
            output_path=os.path.join(
                script_dir, "ticktime_scatter_vs_states_all_kico.png"
            ),
        )
        make_scatter_plot(
            models_kico_v2,
            x_ks,
            y_ks,
            "Number of States",
            title="Average Ticktime of KiCo",
            title_suffix="filtered",
            outlier_mask=filt_mask_ks,
            output_path=os.path.join(
                script_dir, "ticktime_scatter_vs_states_filtered_kico.png"
            ),
        )

        print("\nSaved KiCo states plots (in png/ and pdf/):")
        print("  ticktime_scatter_vs_states_all_kico")
        print("  ticktime_scatter_vs_states_filtered_kico")

    # ── Per-Tick Scatter (across all logs) ───────────────────────────
    log_dirs = [
        os.path.join(base_dir, "logs", "custom"),
        os.path.join(base_dir, "logs", "interpreter"),
    ]

    xs_all: list[float] = []
    ys_all: list[float] = []
    xs_filt: list[float] = []
    ys_filt: list[float] = []
    files_with_active: list[str] = []
    total_dropped: int = 0

    for log_dir in log_dirs:
        if not os.path.isdir(log_dir):
            continue
        for fname in sorted(Path(log_dir).glob("*.json")):
            with open(fname) as f:
                data = json.load(f)
            entries = data.get("outputs", data)
            active_states = extract_active_states(entries)
            ticktimes = extract_ticktimes(entries)

            # Ensure both arrays have the same length (extract_active_states pads to len(entries))
            if len(active_states) != len(ticktimes):
                continue

            mask = ~np.isnan(active_states) & ~np.isnan(ticktimes)

            # Apply outlier thresholds
            if OUTLIER_MAX_TICKTIME is not None:
                mask_filtered = mask & (ticktimes <= OUTLIER_MAX_TICKTIME)
            else:
                mask_filtered = np.copy(mask)
            if OUTLIER_MAX_ACTIVESTATES is not None:
                mask_filtered = mask_filtered & (
                    active_states <= OUTLIER_MAX_ACTIVESTATES
                )

            x_all = active_states[mask]
            y_all = ticktimes[mask]

            x_filt = active_states[mask_filtered]
            y_filt = ticktimes[mask_filtered]

            xs_all.extend(x_all.tolist())
            ys_all.extend(y_all.tolist())
            xs_filt.extend(x_filt.tolist())
            ys_filt.extend(y_filt.tolist())

            n_dropped_in_file = int(np.sum(mask) - np.sum(mask_filtered))
            total_dropped += n_dropped_in_file
            if np.any(mask):
                files_with_active.append(fname.stem)

    # Plot ALL data
    if len(xs_all) > 0:
        xs_arr = np.array(xs_all, dtype=float)
        ys_arr = np.array(ys_all, dtype=float)

        fig, ax = plt.subplots(figsize=(FIG_WIDTH, FIG_HEIGHT), dpi=300)
        ax.scatter(xs_arr, ys_arr, s=8, alpha=0.15, edgecolors="none")

        if len(ys_arr) >= 2:
            slope, intercept = float("nan"), float("nan")
            r2_quad = float("nan")
            if SHOW_LINEAR_FIT:
                slope, intercept = np.polyfit(xs_arr, ys_arr, 1)
                x_range = np.linspace(xs_arr.min(), xs_arr.max(), 2)
                ax.plot(
                    x_range,
                    slope * x_range + intercept,
                    "r--",
                    alpha=0.6,
                    linewidth=1.5,
                    label="Linear fit",
                )

            # Quadratic fit (degree 2)
            if SHOW_QUADRATIC_FIT and len(ys_arr) >= 3:
                ss_tot = np.sum((ys_arr - np.mean(ys_arr)) ** 2)
                coeffs = np.polyfit(xs_arr, ys_arr, 2)
                p_quad = np.poly1d(coeffs)
                x_range_q = np.linspace(xs_arr.min(), xs_arr.max(), 300)
                ax.plot(
                    x_range_q,
                    p_quad(x_range_q),
                    "b:",
                    alpha=0.55,
                    linewidth=1.2,
                    label="Quadratic fit",
                )

                ss_res = np.sum((ys_arr - p_quad(xs_arr)) ** 2)
                r2_quad = (1 - ss_res / ss_tot) if ss_tot > 0 else float("nan")
        else:
            slope = intercept = float("nan")
            r2_quad = float("nan")

        corr = (
            float(np.corrcoef(xs_arr, ys_arr)[0, 1])
            if len(ys_arr) >= 2
            else float("nan")
        )
        r_val, p_val = (
            _corr_with_p(xs_arr, ys_arr) if len(ys_arr) >= 2 else (float("nan"), None)
        )
        ci_low, ci_high = _confidence_interval(xs_arr, ys_arr)
        ci_text = (
            (f"95% CI = [{ci_low:.3f}, {ci_high:.3f}]")
            if not np.isnan(ci_low)
            else "95% CI = N/A"
        )

        ax.set_xlabel("Active States")
        ax.set_ylabel("Ticktime (ms)")
        log_dir_names = " + ".join(
            os.path.basename(d) for d in log_dirs if os.path.isdir(d)
        )
        ax.set_title("Per-Tick Ticktime of Interpreter")
        ax.grid(True, alpha=0.3)
        y_min_a = ys_arr.min()
        y_max_a = np.percentile(ys_arr, 99)
        y_margin_a = (y_max_a - y_min_a) * Y_MARGIN_FACTOR if y_max_a > y_min_a else 1.0
        ax.set_ylim(y_min_a - y_margin_a, y_max_a + y_margin_a)

        r_text_lines = []
        n_pts_all = len(ys_arr)
        r_text_lines.append(f"$n$ = {n_pts_all:,}")
        if not np.isnan(r_val) and SHOW_LINEAR_FIT:
            r_text_lines.append(f"$r$ = {r_val:.4f}")
            r_text_lines.append(ci_text)

        # Quadratic fit R² (degree 2)
        if SHOW_QUADRATIC_FIT and n_pts_all >= 3 and not np.isnan(r2_quad):
            r_text_lines.append(f"Quadratic $R^2$ = {r2_quad:.4f}")

        r_text = "\n".join(r_text_lines)
        ax.text(
            0.05,
            0.95,
            r_text,
            transform=ax.transAxes,
            fontsize=12,
            verticalalignment="top",
            horizontalalignment="left",
            bbox=dict(boxstyle="round,pad=0.4", facecolor="white", alpha=0.7),
        )

        # Legend for fit lines
        fit_lines = [
            l
            for l in ax.get_lines()
            if l.get_label().startswith(("Linear fit", "Quadratic fit"))
        ]
        fit_labels = [l.get_label() for l in fit_lines]
        if len(fit_lines) >= 1:
            ax.legend(
                handles=fit_lines, labels=fit_labels, fontsize=10, loc="lower right"
            )

        fig.tight_layout()
        save_figure(fig, "per_tick_active_states_all.png")
        plt.close(fig)
        print(f"\nPer-tick scatter (all logs): r={r_val:.4f}, n={len(xs_arr):,}")
        print(
            f"  Saved to png/per_tick_active_states_all.png and "
            f"pdf/per_tick_active_states_all.pdf ({len(xs_arr):,} points)"
        )

    # Plot FILTERED data (only if we have remaining data)
    if len(xs_filt) > 0:
        xs_f = np.array(xs_filt, dtype=float)
        ys_f = np.array(ys_filt, dtype=float)

        fig, ax = plt.subplots(figsize=(FIG_WIDTH, FIG_HEIGHT), dpi=300)
        ax.scatter(xs_f, ys_f, s=8, alpha=0.15, edgecolors="none")

        if len(ys_f) >= 2:
            if SHOW_LINEAR_FIT:
                slope, intercept = np.polyfit(xs_f, ys_f, 1)
                x_range = np.linspace(xs_f.min(), xs_f.max(), 2)
                ax.plot(
                    x_range,
                    slope * x_range + intercept,
                    "r--",
                    alpha=0.6,
                    linewidth=1.5,
                    label="Linear fit",
                )

                # Quadratic fit (degree 2)
                if SHOW_QUADRATIC_FIT and len(ys_f) >= 3:
                    ss_tot_f = np.sum((ys_f - np.mean(ys_f)) ** 2)
                    coeffs = np.polyfit(xs_f, ys_f, 2)
                    p_quad = np.poly1d(coeffs)
                    x_range_q = np.linspace(xs_f.min(), xs_f.max(), 300)
                    ax.plot(
                        x_range_q,
                        p_quad(x_range_q),
                        "b:",
                        alpha=0.55,
                        linewidth=1.2,
                        label="Quadratic fit",
                    )

                    ss_res = np.sum((ys_f - p_quad(xs_f)) ** 2)
                    r2_quad_f = (
                        (1 - ss_res / ss_tot_f) if ss_tot_f > 0 else float("nan")
                    )
            else:
                slope = intercept = float("nan")
                r2_quad_f = float("nan")
        else:
            slope = intercept = float("nan")
            r2_quad_f = float("nan")

        corr_f = (
            float(np.corrcoef(xs_f, ys_f)[0, 1]) if len(ys_f) >= 2 else float("nan")
        )
        r_val_f, p_val_f = (
            _corr_with_p(xs_f, ys_f) if len(ys_f) >= 2 else (float("nan"), None)
        )
        ci_low_f, ci_high_f = _confidence_interval(xs_f, ys_f)
        ci_text_f = (
            (f"95% CI = [{ci_low_f:.3f}, {ci_high_f:.3f}]")
            if not np.isnan(ci_low_f)
            else "95% CI = N/A"
        )

        ax.set_xlabel("Active States")
        ax.set_ylabel("Ticktime (ms)")
        ax.set_title("Per-Tick Ticktime of Interpreter (filtered)")
        # Compute tight y-limits from data with a small margin
        y_min_f = ys_f.min()
        y_max_f = np.percentile(ys_f, 99)
        y_margin = (y_max_f - y_min_f) * Y_MARGIN_FACTOR if y_max_f > y_min_f else 1.0
        ax.set_ylim(y_min_f - y_margin, y_max_f + y_margin)
        ax.grid(True, alpha=0.3)

        r_text_lines = []
        n_pts_f = len(ys_f)
        r_text_lines.append(f"$n$ = {n_pts_f:,}")
        if not np.isnan(r_val_f) and SHOW_LINEAR_FIT:
            r_text_lines.append(f"$r$ = {r_val_f:.4f}")
            r_text_lines.append(ci_text_f)

        # Quadratic fit R² (degree 2)
        if SHOW_QUADRATIC_FIT and n_pts_f >= 3 and not np.isnan(r2_quad_f):
            r_text_lines.append(f"Quadratic $R^2$ = {r2_quad_f:.4f}")

        r_text = "\n".join(r_text_lines)
        ax.text(
            0.05,
            0.95,
            r_text,
            transform=ax.transAxes,
            fontsize=12,
            verticalalignment="top",
            horizontalalignment="left",
            bbox=dict(boxstyle="round,pad=0.4", facecolor="white", alpha=0.7),
        )

        # Legend for fit lines
        fit_lines = [
            l
            for l in ax.get_lines()
            if l.get_label().startswith(("Linear fit", "Quadratic fit"))
        ]
        fit_labels = [l.get_label() for l in fit_lines]
        if len(fit_lines) >= 1:
            ax.legend(
                handles=fit_lines, labels=fit_labels, fontsize=10, loc="lower right"
            )

        fig.tight_layout()
        save_figure(fig, "per_tick_active_states_filtered.png")
        plt.close(fig)
        print(f"\nPer-tick scatter (filtered): r={r_val_f:.4f}, n={len(xs_f):,}")
        if total_dropped > 0:
            print(
                f"  Saved to png/per_tick_active_states_filtered.png and "
                f"pdf/per_tick_active_states_filtered.pdf "
                f"({len(xs_f):,} ticks, {total_dropped:,} outliers dropped)"
            )
        else:
            print(
                f"  Saved to png/per_tick_active_states_filtered.png and "
                f"pdf/per_tick_active_states_filtered.pdf "
                f"({len(xs_f):,} ticks, no filtering applied)"
            )
    else:
        print("\nPer-tick scatter (filtered): no data remaining after filtering.")

    # Zoomed per-tick plot — uses ALL data points for fits, but displays a
    # tighter window (configured above) so smaller values are visible.
    if len(xs_arr) > 0 and (ZOOM_X_MIN is not None or ZOOM_Y_MIN is not None):
        xs_z = np.array(xs_all, dtype=float)
        ys_z = np.array(ys_all, dtype=float)

        fig_zoom, ax_zoom = plt.subplots(figsize=(FIG_WIDTH, FIG_HEIGHT), dpi=300)
        ax_zoom.scatter(xs_z, ys_z, s=8, alpha=0.15, edgecolors="none")

        # Initialize all variables before conditional blocks
        corr_z = z_slope = z_intercept = z_r2_quad = float("nan")
        r_val_z = float("nan")
        ci_text_z = "95% CI = N/A"
        x_min_z = ZOOM_X_MIN if ZOOM_X_MIN is not None else xs_z.min()
        x_max_z = ZOOM_X_MAX if ZOOM_X_MAX is not None else xs_z.max()
        y_min_z = ZOOM_Y_MIN if ZOOM_Y_MIN is not None else ys_z.min()
        y_max_z = ZOOM_Y_MAX if ZOOM_Y_MAX is not None else ys_z.max()

        if len(ys_z) >= 2:
            r_val_z, p_val_z = _corr_with_p(xs_z, ys_z)

        if SHOW_LINEAR_FIT and len(ys_z) >= 2:
            corr_z = float(np.corrcoef(xs_z, ys_z)[0, 1])
            ci_low_z, ci_high_z = _confidence_interval(xs_z, ys_z)
            ci_text_z = (
                f"95% CI = [{ci_low_z:.3f}, {ci_high_z:.3f}]"
                if not np.isnan(ci_low_z)
                else "95% CI = N/A"
            )
            z_slope, z_intercept = np.polyfit(xs_z, ys_z, 1)
            x_range_z = np.linspace(x_min_z, x_max_z, 2)
            ax_zoom.plot(
                x_range_z,
                z_slope * x_range_z + z_intercept,
                "r--",
                alpha=0.6,
                linewidth=1.5,
                label="Linear fit",
            )

        if SHOW_QUADRATIC_FIT and len(ys_z) >= 3:
            ss_tot_z = np.sum((ys_z - np.mean(ys_z)) ** 2)
            coeffs_z = np.polyfit(xs_z, ys_z, 2)
            p_quad_z = np.poly1d(coeffs_z)
            x_range_qz = np.linspace(x_min_z, x_max_z, 300)
            ax_zoom.plot(
                x_range_qz,
                p_quad_z(x_range_qz),
                "b:",
                alpha=0.55,
                linewidth=1.2,
                label="Quadratic fit",
            )

            ss_res_z = np.sum((ys_z - p_quad_z(xs_z)) ** 2)
            z_r2_quad = (1 - ss_res_z / ss_tot_z) if ss_tot_z > 0 else float("nan")

        n_pts_z = len(ys_z)
        r_text_lines_z = []
        r_text_lines_z.append(f"$n$ = {n_pts_z:,}")

        if not np.isnan(corr_z) and SHOW_LINEAR_FIT:
            r_text_lines_z.append(f"$r$ = {r_val_z:.4f}")
            r_text_lines_z.append(ci_text_z)

        if SHOW_QUADRATIC_FIT and n_pts_z >= 3 and not np.isnan(z_r2_quad):
            r_text_lines_z.append(f"Quadratic $R^2$ = {z_r2_quad:.4f}")

        ax_zoom.set_xlabel("Active States")
        ax_zoom.set_ylabel("Ticktime (ms)")
        ax_zoom.set_xlim(x_min_z, x_max_z)
        ax_zoom.set_ylim(y_min_z, y_max_z)
        ax_zoom.set_title("Per-Tick Ticktime of Interpreter (zoomed)")
        ax_zoom.grid(True, alpha=0.3)

        r_text_z = "\n".join(r_text_lines_z)
        ax_zoom.text(
            0.05,
            0.95,
            r_text_z,
            transform=ax_zoom.transAxes,
            fontsize=12,
            verticalalignment="top",
            horizontalalignment="left",
            bbox=dict(boxstyle="round,pad=0.4", facecolor="white", alpha=0.7),
        )

        fit_lines_z = [
            l
            for l in ax_zoom.get_lines()
            if l.get_label().startswith(("Linear fit", "Quadratic fit"))
        ]
        fit_labels_z = [l.get_label() for l in fit_lines_z]
        if len(fit_lines_z) >= 1:
            ax_zoom.legend(
                handles=fit_lines_z, labels=fit_labels_z, fontsize=10, loc="lower right"
            )

        fig_zoom.tight_layout()
        save_figure(fig_zoom, "per_tick_active_states_zoomed.png")
        plt.close(fig_zoom)
        print(f"\nPer-tick scatter (zoomed): r={r_val_z:.4f}, n={n_pts_z:,}")
        print(
            f"  Saved to png/per_tick_active_states_zoomed.png and "
            f"pdf/per_tick_active_states_zoomed.pdf ({n_pts_z:,} points, "
            f"x=[{x_min_z:.1f}, {x_max_z:.1f}], y=[{y_min_z:.1f}, {y_max_z:.1f}])"
        )

    else:
        print("\nPer-tick scatter (zoomed): no zoom limits configured — skipped.")
