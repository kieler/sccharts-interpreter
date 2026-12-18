"""Scatter plot of relative ticktime (interpreter / compiler) vs model properties.

Loads all paired interpreter + kico logs, computes mean relative ticktime per
model, and produces scatter plots for each dimension:
    - number of states
    - number of transitions
    - number of variables
    - average number of active states

Each dimension gets two plots:
    - all data  (no filtering)
    - filtered  (outliers excluded)
"""

import json
import os
from pathlib import Path

import numpy as np
from log2graph import (
    FIG_HEIGHT,
    FIG_WIDTH,
    apply_paper_style,
    extract_active_states,
    extract_ticktimes,
    save_figure,
)
from matplotlib import pyplot as plt
from scipy.stats import pearsonr
from scipy.stats import t as t_dist

# ── Outlier thresholds ───────────────────────────────────────────────────
# A model is excluded from filtered plots if it exceeds ANY threshold.
OUTLIER_MAX_TICKTIME: float | None = None
OUTLIER_MAX_STATES: int | None = 40
OUTLIER_MAX_TRANSITIONS: int | None = None
OUTLIER_MAX_VARIABLES: int | None = None
OUTLIER_MAX_ACTIVESTATES: int | None = None
SHOW_QUADRATIC_FIT: bool = False
SHOW_LINEAR_FIT: bool = True

# ── Helpers ──────────────────────────────────────────────────────────────


def _corr_with_p(x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """Compute Pearson r and its two-tailed p-value."""
    if len(x) < 2 or len(y) < 2:
        return float("nan"), float("nan")
    r, p = pearsonr(x, y)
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
) -> tuple[float, float]:
    """Compute confidence interval for Pearson correlation via Fisher z-transform."""
    if len(x) < 3 or len(y) < 3:
        return float("nan"), float("nan")
    r, _ = pearsonr(x, y)
    if np.isnan(r):
        return r, float("nan")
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
        if max_ticktime is not None and m["interp_ticktime"] > max_ticktime:
            reasons.append(f"ticktime={m['interp_ticktime']:.0f}ms > {max_ticktime}")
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
    title: str = "Interpreter Ticktime Relative to Compiler",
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
    ax.set_ylabel("Relative Ticktime\n(Interpreter / Compiler)")
    ax.set_title(f"{title} ({title_suffix})" if title_suffix else title)
    ax.grid(True, axis="y", alpha=0.3)

    # Correlation badge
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
        badge_lines = [
            f"$n$ = {n_pts}",
            (f"$r$ = {corr:.4f}" if show_linear_fit else "$r$ = N/A"),
        ]
    else:
        badge_lines = ["Correlation: N/A", "N/A"]

    # "without max-point" fragility check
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

    lines = [
        l
        for l in ax.get_lines()
        if l.get_label().startswith(("Linear fit", "Quadratic fit"))
    ]
    labels = [l.get_label() for l in lines]
    if len(lines) >= 1:
        ax.legend(
            handles=lines,
            labels=labels,
            fontsize=12,
            loc="lower right",
            bbox_to_anchor=(0.93, 0.03),
        )

    fig.tight_layout()
    if output_path:
        save_figure(fig, output_path)
    plt.close(fig)

    return corr, slope


# ── Data loading ─────────────────────────────────────────────────────────


def load_paired_logs(
    interpreter_dir: str, compiler_dir: str
) -> tuple[list[dict], list[str]]:
    """Load paired interpreter + kico logs and return per-model summaries.

    Each model dict contains:
        filename, interp_ticktime, kico_ticktime, relative_ticktime,
        states, transitions, variables, avg_activeStates
    Returns (models, unpaired_filenames).
    """
    results: list[dict] = []
    unpaired: list[str] = []

    interpreter_files = {f.stem: f for f in Path(interpreter_dir).glob("*.json")}
    compiler_files = {f.stem: f for f in Path(compiler_dir).glob("*.json")}

    common_stems = sorted(set(interpreter_files) & set(compiler_files))
    only_interp = sorted(set(interpreter_files) - set(compiler_files))
    only_comp = sorted(set(compiler_files) - set(interpreter_files))

    for stem in only_interp:
        unpaired.append(f"{stem} (interpreter only)")
    for stem in only_comp:
        unpaired.append(f"{stem} (compiler only)")

    for stem in common_stems:
        with open(interpreter_files[stem]) as f:
            interp_data = json.load(f)
        with open(compiler_files[stem]) as f:
            comp_data = json.load(f)

        interp_entries = interp_data.get("outputs", interp_data)
        comp_entries = comp_data.get("outputs", comp_data)

        interp_ticktimes = np.array(extract_ticktimes(interp_entries))
        comp_ticktimes = np.array(extract_ticktimes(comp_entries))
        active_states = extract_active_states(interp_entries)

        if len(interp_ticktimes) == 0 or len(comp_ticktimes) == 0:
            continue

        model_info = interp_data.get("model_info", {})

        results.append(
            {
                "filename": stem,
                "interp_ticktime": float(np.mean(interp_ticktimes)),
                "kico_ticktime": float(np.mean(comp_ticktimes)),
                "relative_ticktime": float(np.mean(interp_ticktimes))
                / float(np.mean(comp_ticktimes))
                if np.mean(comp_ticktimes) > 0
                else float("inf"),
                "states": int(model_info.get("states", 0)),
                "transitions": int(model_info.get("transitions", 0)),
                "variables": int(model_info.get("variables", 0)),
                "avg_activeStates": float(np.mean(active_states))
                if len(active_states) > 0
                else 0.0,
            }
        )

    return results, unpaired


# ── Main ─────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    apply_paper_style()
    script_dir = os.path.dirname(os.path.abspath(__file__))
    base_dir = os.path.join(script_dir, "..")
    interpreter_dir = os.path.join(base_dir, "logs", "interpreter")
    compiler_dir = os.path.join(base_dir, "logs", "kico")

    models, unpaired = load_paired_logs(interpreter_dir, compiler_dir)

    print(f"Loaded {len(models)} paired models\n")

    if unpaired:
        for f in unpaired:
            print(f"  Unpaired (skipped): {f}")
        print()

    # Threshold summary
    active_limits: list[str] = []
    for name, val in [
        ("ticktime", OUTLIER_MAX_TICKTIME),
        ("states", OUTLIER_MAX_STATES),
        ("transitions", OUTLIER_MAX_TRANSITIONS),
        ("variables", OUTLIER_MAX_VARIABLES),
        ("active_states", OUTLIER_MAX_ACTIVESTATES),
    ]:
        if val is not None:
            active_limits.append(f"{name} <= {val}")

    threshold_line = (
        ", ".join(active_limits) if active_limits else "None (no filtering)"
    )
    print(f"Outlier thresholds: {threshold_line}\n")

    # Apply outlier filter
    outlier_mask, excluded = filter_models(
        models,
        OUTLIER_MAX_TICKTIME,
        OUTLIER_MAX_STATES,
        OUTLIER_MAX_TRANSITIONS,
        OUTLIER_MAX_VARIABLES,
        OUTLIER_MAX_ACTIVESTATES,
    )
    if excluded:
        for fname, reasons in excluded:
            print(f"  Excluded {fname}: {reasons}")
    else:
        print("No outliers detected.\n")

    # Dimensions to plot
    dims = [
        ("states", "Number of States"),
        ("transitions", "Number of Transitions"),
        ("variables", "Number of Variables"),
        ("avg_activeStates", "Average Active States"),
    ]

    y_vals = np.array([m["relative_ticktime"] for m in models])

    # ── Correlation coefficients (terminal output) ────────────────────
    print("Correlation coefficients — ALL models:")
    for dim_key, x_label in dims:
        x_vals = np.array([m[dim_key] for m in models])
        r, p = _corr_with_p(x_vals, y_vals)
        print(f"  vs {x_label}: r={r:.4f}, n={len(x_vals)}")
        if len(x_vals) >= 3:
            max_idx = np.argmax(x_vals)
            x_alt = np.delete(x_vals, max_idx)
            y_alt = np.delete(y_vals, max_idx)
            r_alt, _ = _corr_with_p(x_alt, y_alt)
            print(f"    (without max-point: r={r_alt:.4f})")

    print("\nCorrelation coefficients — FILTERED models:")
    for dim_key, x_label in dims:
        x_vals = np.array([m[dim_key] for m in models])
        x_filt = x_vals[outlier_mask]
        y_filt = y_vals[outlier_mask]
        r, p = (
            _corr_with_p(x_filt, y_filt) if len(x_filt) >= 2 else (float("nan"), None)
        )
        print(f"  vs {x_label}: r={r:.4f}, n={len(x_filt)}")
        if len(x_filt) >= 3:
            max_idx = np.argmax(x_filt)
            x_alt = np.delete(x_filt, max_idx)
            y_alt = np.delete(y_filt, max_idx)
            r_alt, _ = _corr_with_p(x_alt, y_alt)
            print(f"    (without max-point: r={r_alt:.4f})")

    # ── Scatter plots (two-pass per dimension) ────────────────────────
    saved_files: list[str] = []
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
                script_dir, f"relative_scatter_vs_{dim_key}_all.png"
            ),
        )
        saved_files.append(f"  relative_scatter_vs_{dim_key}_all")

        # 2. Filtered data
        slope_filt, _ = make_scatter_plot(
            models,
            x_vals,
            y_vals,
            x_label,
            title_suffix="filtered",
            outlier_mask=outlier_mask,
            output_path=os.path.join(
                script_dir, f"relative_scatter_vs_{dim_key}_filtered.png"
            ),
        )
        saved_files.append(
            f"  relative_scatter_vs_{dim_key}_filtered"
            " (inlier-only — outliers excluded)"
        )

    print("\nSaved plots (in png/ and pdf/):")
    for f in saved_files:
        print(f)
