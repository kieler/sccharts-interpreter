"""
Plot log files from test runs using matplotlib.

Every figure is saved twice: as a PNG in ``graphs/png/`` and as a vector PDF
in ``graphs/pdf/`` (see :func:`save_figure`).  The *output_path* argument only
supplies the file stem — its directory is ignored.

Usage example (single file):
    >>> from testing.log2graph import log_to_graph
    >>> log_to_graph(
    ...     "logs/custom/steam_boiler.json",
    ...     {
    ...         "WaterLevel": ("area", {"color": "blue", "alpha": 0.7}),
    ...         "Mode": ("line", {"color": "green", "linewidth": 2}),
    ...     },
    ...     output_path="output.png",
    ... )

Usage example (multiple files on one graph):
    >>> log_to_graph(
    ...     [
    ...         "./logs/custom/steam_boiler.json",
    ...         "./logs/custom/steam_boiler_comp.json",
    ...         "./logs/custom/steam_boiler_exp.json",
    ...     ],
    ...     {
    ...         # Per-log styles (one entry per log file)
    ...         "WaterLevel": [
    ...             ("area", {"color": "blue", "alpha": 0.5, "label": "Original"}),
    ...             ("area", {"color": "darkblue", "alpha": 0.3}),
    ...             ("area", {"color": "lightblue", "alpha": 0.4}),
    ...         ],
    ...         # Shared style across all logs (auto-label suffixing)
    ...         "Mode": ("line", {"color": "green"}),
    ...     },
    ...     labels=["Original", "Compiled", "KiCo"],  # overrides auto filename labels
    ...     output_path="comparison.png",
    ... )

Plot spec format:
    variable -> (plot_type, color_or_kwargs...)          # single log
    variable -> [(entry_per_log_file)]                    # multiple logs
        plot_type: 'bar', 'line', 'area', or 'linebreak'
        color: string passed as the 'color' kwarg
        linestyle (only for line/linebreak): optional 3rd element ('-', '--', etc.)

The 'linebreak' type inserts NaN at large consecutive jumps so matplotlib
won't draw connecting lines across discontinuities. It accepts an options
dict as a 4th tuple element (after linestyle) or as keys in the dict form:

        "Mode": ("linebreak", "green", "-", {"break_threshold": 0.5}),
        "Mode": {"type": "linebreak", "color": "red", "linewidth": 2, "break_threshold": "auto"},

For more control, pass a dict of keyword arguments instead:
    >>> log_to_graph(
    ...     "logs/custom/steam_boiler.json",
    ...     {
    ...         "WaterLevel": ("bar", {"color": "blue", "alpha": 0.6}),
    ...         "Mode": ("line", {"color": "green", "linewidth": 2}),
    ...         "M1": ("line", {"color": "red", "linestyle": "--"}),
    ...     },
    ... )

Multiple bars draw on top of each other at the same x position.
Each variable gets its own y-axis scale by default.
Use the 'axis' attribute to share a secondary axis between variables:

    >>> log_to_graph(
    ...     "logs/custom/steam_boiler.json",
    ...     {
    ...         "WaterLevel": ("area", {"color": "blue"}),
    ...         "M1": ("line", {"color": "red", "axis": "shared"}),
    ...         "Mode": ("line", {"color": "green", "axis": "shared"}),
    ...     },
    ... )

Bar groups (when there are multiple bar variables):
    - All bars draw centered at the same x tick (overlaid by default).
    - Use 'width' in attrs to control bar width.

Difference-to-reference plotting ('baseline'):
    Add 'baseline': <log index> to a variable's plot config to plot that
    variable as the difference to the same variable in another log file
    (the reference).  The reference log itself is not plotted for that
    variable; in a per-log style list its entry may be None (or anything —
    it is ignored).  Requires multiple log files with equal tick counts
    (logs are aligned by tick index).  A dashed zero line marks the
    reference level.

        "WaterLevel": [
            None,  # reference log (index 0) — excluded from the plot
            ("line", {"color": "blue", "baseline": 0}),
        ],

    Separately, a None entry in a per-log style list skips that log for
    the variable.
"""

from __future__ import annotations

import json
import math
import textwrap
from pathlib import Path
from typing import Any, Dict, List, Literal, Tuple

import matplotlib.pyplot as plt
import numpy as np

PlotType = Literal["bar", "line", "area", "linebreak"]

# Directory containing this module — output folders are anchored here.
GRAPHS_DIR = Path(__file__).resolve().parent

# ── Figure sizing for LaTeX (A4) inclusion ──────────────────────────────
# Figures are produced close to the size they will appear in the document
# (~A4 text width), so fonts stay readable when scaled via
# \includegraphics[width=\linewidth].  Tune these to taste.
FIG_WIDTH: float = 6.5  # inches — approx. A4 text width
FIG_HEIGHT: float = 4.5  # inches
BASE_FONT_SIZE: float = 12  # points — base text size for all plots


def apply_paper_style() -> None:
    """Configure matplotlib so plot text is readable in LaTeX documents."""
    plt.rcParams.update({"font.size": BASE_FONT_SIZE})


def save_figure(
    fig: plt.Figure, output_path: str | Path, dpi: int | None = None
) -> Tuple[Path, Path]:
    """Save *fig* as both a PNG and a PDF.

    The stem of *output_path* is used as the file name; the figure is written
    to ``graphs/png/<stem>.png`` and ``graphs/pdf/<stem>.pdf`` (directories are
    created on demand).  *dpi* is forwarded to the PNG save only — the PDF is
    vector, so resolution does not apply to it.

    Args:
        fig: The matplotlib figure to save.
        output_path: Path (or bare file name) whose stem names the output
            files.  Its directory component is ignored.
        dpi: Optional resolution (in dots per inch) for the PNG output.

    Returns:
        A ``(png_path, pdf_path)`` tuple.
    """
    stem = Path(output_path).stem
    png_path = GRAPHS_DIR / "png" / f"{stem}.png"
    pdf_path = GRAPHS_DIR / "pdf" / f"{stem}.pdf"
    png_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    if dpi is not None:
        fig.savefig(png_path, dpi=dpi)
    else:
        fig.savefig(png_path)
    fig.savefig(pdf_path)
    return png_path, pdf_path


def _resolve_labelstyle(style) -> dict[str, Any]:
    """Convert a shorthand labelstyle (str/tuple) to matplotlib font dict."""
    if style is None:
        return {}
    if isinstance(style, str):
        props: dict[str, Any] = {}
        if "bold" in style.lower():
            props["weight"] = "bold"
        if "italic" in style.lower():
            props["style"] = "italic"
        if "underline" in style.lower():
            props["fontproperties"] = None  # placeholder; handled separately
        return props
    if isinstance(style, tuple):
        props: dict[str, Any] = {}
        for s in style:
            props.update(_resolve_labelstyle(s))
        return props
    return {}


def _normalize_single_entry(
    name: str,
    value: Any,
) -> Tuple[PlotType, Dict[str, Any], str | None, dict[str, Any] | None, int | None]:
    """Normalize a single plot_spec entry (tuple or dict) into (type, attrs, axis_key, label_style, baseline)."""
    if isinstance(value, tuple):
        ptype = value[0]
        if ptype not in ("bar", "line", "area", "linebreak"):
            raise ValueError(f"Invalid plot type '{ptype}' for variable '{name}'.")

        attrs: Dict[str, Any] = {}
        if len(value) >= 2:
            color_arg = value[1]
            if isinstance(color_arg, dict):
                attrs.update(color_arg)
            else:
                attrs["color"] = color_arg

        if len(value) >= 3 and ptype in ("line", "linebreak"):
            attrs["linestyle"] = value[2]

        # Support a 4th element as an options dict (applies to all types).
        if len(value) >= 4 and isinstance(value[3], dict):
            attrs.update(value[3])
    elif isinstance(value, dict):
        ptype = value.get("type", "line")
        if ptype not in ("bar", "line", "area", "linebreak"):
            raise ValueError(f"Invalid plot type '{ptype}' for variable '{name}'.")
        attrs = dict(value)
    else:
        raise ValueError(
            f"Invalid spec for variable '{name}': expected tuple or dict, got {type(value).__name__}"
        )

    # Resolve label (defaults to variable name; auto-suffix handled by caller) and optional labelstyle
    if "label" not in attrs:
        attrs["label"] = name
    ls = attrs.pop("labelstyle", None)
    label_style: dict[str, Any] | None = None
    if ls is not None:
        label_style = _resolve_labelstyle(ls)

    axis_key = attrs.pop("axis", None)
    baseline = attrs.pop("baseline", None)
    return ptype, attrs, axis_key, label_style, baseline


def _has_explicit_label(value: Any) -> bool:
    """True if a plot_spec entry sets an explicit ``"label"`` key.

    The single-log auto-label suffix is only meant for variables whose label
    is still the bare variable name; an explicit label is already
    self-describing, so appending the log file name to it is redundant.
    """
    if isinstance(value, dict):
        return "label" in value
    if isinstance(value, tuple):
        # The label may ride along in the attrs dict (2nd element) or the
        # options dict (4th element).
        return any(isinstance(elem, dict) and "label" in elem for elem in value[1:])
    return False


def log_to_graph(
    log_path: str | Path | list[str | Path],
    plot_spec: Any,
    output_path: str | Path = "output.png",
    title: str = "",
    left_ylabel: str = "Primary Scale",
    right_ylabel: str = "",
    left_yticks: list[float] | None = None,
    right_yticks: list[float] | None = None,
    left_ylim: tuple[float, float] | None = None,
    right_ylim: tuple[float, float] | None = None,
    legend_kwargs: dict[str, Any] | None = None,
    labels: list[str] | None = None,
    figsize: tuple[float, float] | None = None,
) -> None:
    """Create a matplotlib figure from one or more test run log files.

    Args:
        log_path: A single path to a JSON log file, **or** a list of paths.
            When multiple paths are given, the same variables are plotted on
            the shared axes for every log (overlaid).
        plot_spec: Dict mapping variable names to plot config.  When *log_path*
            is a single file, each value is ``(type, args...)`` or ``{...}``.
            When *log_path* is a list, each value can be:

            - a single entry — shared style across all logs, labels auto-suffixed;
            - a **list** of entries (one per log) — fully independent styling.

            A config may include ``"baseline": <log index>`` to plot the
            variable as the difference to the same variable in that (reference)
            log — see the module docstring.  ``None`` entries in a per-log list
            skip that log for the variable.

        output_path: Path (or file name) whose stem names the output files.
            The figure is saved as ``graphs/png/<stem>.png`` and
            ``graphs/pdf/<stem>.pdf``; the directory of *output_path* is
            ignored.  See :func:`save_figure`.
        title: Figure title (defaults to "Test Run Results").
        left_ylabel: Label for the primary (left) Y-axis.
        right_ylabel: Label for secondary (right) Y-axis(es).
            Empty string means no label is shown on the right axis.
        left_yticks: Custom tick positions for the left Y-axis.
            None uses matplotlib auto-ticks.
        right_yticks: Custom tick positions for the right Y-axis(es).
            None uses matplotlib auto-ticks.
        left_ylim: Y-axis limits (min, max) for the primary (left) axis.
        right_ylim: Y-axis limits (min, max) for secondary (right) axes.
        legend_kwargs: Optional dict of keyword arguments passed to
            ``matplotlib.axes.Axes.legend()`` (e.g. ``{"title": "Legend"}``,
            ``{"fontsize": 10, "loc": "upper left"}``). Use the per-variable
            ``"label"`` key in a plot config to customise individual legend labels.
        labels: Optional list of label strings (one per log file).  Used as the
            identifier for each file in the legend.  When *log_path* is a single
            file, ``labels`` acts as the suffix applied to every variable that
            does not carry an explicit ``"label"`` in its plot config (e.g.
            ``(Original)``); variables with an explicit label keep it verbatim.
            When omitted, the stem of each log file is used as the suffix.
        figsize: Optional ``(width, height)`` of the figure in inches; controls
            the aspect ratio.  Defaults to ``(FIG_WIDTH, FIG_HEIGHT)``.  A wider
            figure gives the plot more horizontal room — note that scaling it
            to ``\\linewidth`` in LaTeX renders the text proportionally smaller.
            The legend is placed below the plot by default (never on top of the
            data) unless *legend_kwargs* specifies an explicit ``loc``.

    Raises:
        FileNotFoundError: If any log_path doesn't exist.
        ValueError: If a log file is empty or plot_spec has invalid entries.
    """
    apply_paper_style()

    # ---- normalise log_path into a list ----
    if isinstance(log_path, (str, Path)):
        log_paths: List[Path] = [Path(log_path)]
    else:
        log_paths = [Path(p) for p in log_path]

    for p in log_paths:
        if not p.exists():
            raise FileNotFoundError(f"Log file not found: {p}")

    # ---- resolve labels per log ----
    n_logs = len(log_paths)
    if labels is not None:
        if len(labels) != n_logs:
            raise ValueError(f"Expected {n_logs} labels but got {len(labels)}.")
        file_labels: List[str] = list(labels)
    else:
        file_labels = [p.stem for p in log_paths]

    # ---- load all log data ----
    all_entries: List[List[Dict[str, Any]]] = []
    for log_file in log_paths:
        with open(log_file) as f:
            entries = json.load(f)
        if not entries:
            raise ValueError(f"Log file contains no data: {log_file}")
        # Handle both new wrapper format {"outputs": [...], "model_info": ...} and legacy flat list.
        if isinstance(entries, dict) and "outputs" in entries:
            entries = entries["outputs"]
        all_entries.append(entries)

    n_ticks = len(all_entries[0])

    # ---- expand plot_spec into (name, type, attrs, axis_key, label_style, log_idx, baseline) ----
    expanded_specs: List[
        Tuple[
            str,
            PlotType,
            Dict[str, Any],
            str | None,
            dict[str, Any] | None,
            int,
            int | None,
        ]
    ] = []

    for name in plot_spec:
        value = plot_spec[name]
        is_multi = isinstance(value, list) and n_logs > 1

        if is_multi:
            if len(value) != n_logs:
                raise ValueError(
                    f"Variable '{name}': expected {n_logs} entries "
                    f"(one per log file) but got {len(value)}."
                )
            for log_idx, entry in enumerate(value):
                if entry is None:
                    # None skips this log for this variable (e.g. the baseline log).
                    continue
                ptype, attrs, axis_key, label_style, baseline = _normalize_single_entry(
                    name, entry
                )
                expanded_specs.append(
                    (name, ptype, attrs, axis_key, label_style, log_idx, baseline)
                )
        else:
            # Single entry with multiple logs — only from first log.
            if n_logs > 1:
                base_type, base_attrs, base_axis, _, base_baseline = (
                    _normalize_single_entry(name, value)
                )
                expanded_specs.append(
                    (name, base_type, base_attrs, base_axis, None, 0, base_baseline)
                )
                continue
            # One log — auto-suffix the label with the log name, unless the
            # spec set an explicit label (an explicit label is already
            # self-describing, so the suffix would be redundant).
            base_type, base_attrs, base_axis, _, base_baseline = (
                _normalize_single_entry(name, value)
            )
            # An explicitly empty label suppresses the legend entry; leave
            # it empty instead of suffixing it into a nameless entry.
            label = base_attrs.get("label", name)
            if label and not _has_explicit_label(value):
                base_attrs["label"] = label + f" ({file_labels[0]})"
            expanded_specs.append(
                (name, base_type, base_attrs, base_axis, None, 0, base_baseline)
            )

    # ---- validate baseline (difference-to-reference) usage ----
    baselines = [b for *_, b in expanded_specs if b is not None]
    if baselines:
        if n_logs < 2:
            raise ValueError("'baseline' differences require more than one log file.")
        for b in baselines:
            if not isinstance(b, int) or not 0 <= b < n_logs:
                raise ValueError(
                    f"'baseline' must be a log index between 0 and {n_logs - 1}, got {b!r}."
                )
        tick_counts = {len(entries) for entries in all_entries}
        if len(tick_counts) > 1:
            raise ValueError(
                "Cannot plot baseline differences: log files have differing tick "
                f"counts {sorted(tick_counts)}; logs are aligned by tick index."
            )

    # ---- build figure with potentially multiple y-axes ----
    num_bars = sum(1 for _, t, *_ in expanded_specs if t == "bar")
    bar_width = 0.5

    has_secondary = any(_[3] is not None for _ in expanded_specs)

    fig = plt.figure(
        figsize=figsize if figsize is not None else (FIG_WIDTH, FIG_HEIGHT)
    )

    if has_secondary:
        ax_primary = fig.add_subplot(111)
        axes_by_key: Dict[str | None, plt.Axes] = {None: ax_primary}
        seen_keys: set[str | None] = {None}

        for (
            name,
            ptype,
            attrs,
            axis_key,
            _label_style,
            _log_idx,
            _baseline,
        ) in expanded_specs:
            if axis_key is not None and axis_key not in seen_keys:
                ax_new = ax_primary.twinx()
                if right_ylabel:
                    ax_new.set_ylabel(right_ylabel)
                if right_yticks is not None:
                    ax_new.set_yticks(right_yticks)
                if right_ylim is not None:
                    ax_new.set_ylim(right_ylim)
                axes_by_key[axis_key] = ax_new
                seen_keys.add(axis_key)
    else:
        ax_primary = fig.add_subplot(111)
        axes_by_key = {None: ax_primary}

    # ---- collect data series (per log + variable) ----
    series_map: Dict[tuple[str, int], np.ndarray] = {}
    for log_idx, entries in enumerate(all_entries):
        for name in plot_spec:
            key = (name, log_idx)
            if key not in series_map:
                series_map[key] = _extract_series(entries, name)

    # ---- plot each variable per log ----
    zero_line_axes: list[plt.Axes] = []
    for name, ptype, attrs, axis_key, label_style, log_idx, baseline in expanded_specs:
        ax = axes_by_key[axis_key]
        entries = all_entries[log_idx]
        x = np.arange(len(entries))
        y = series_map.get((name, log_idx), np.array([]))
        if len(y) == 0:
            continue

        if baseline is not None:
            if log_idx == baseline:
                # The reference log itself is not plotted.
                continue
            y = y - series_map[(name, baseline)]
            if not any(ax is a for a in zero_line_axes):
                ax.axhline(
                    0, color="grey", linestyle="--", linewidth=0.8, alpha=0.6, zorder=0
                )
                zero_line_axes.append(ax)

        if ptype == "bar":
            bar_attrs = {k: v for k, v in attrs.items()}
            ax.bar(x, y, **bar_attrs)
        elif ptype == "line":
            line_attrs = {k: v for k, v in attrs.items()}
            if "linestyle" not in line_attrs and "ls" not in line_attrs:
                line_attrs["linestyle"] = "-"
            ax.plot(x, y, **line_attrs)
        elif ptype == "linebreak":
            threshold = attrs.pop("break_threshold", "auto")
            y = _apply_nan_breaks(y, threshold=threshold)
            line_attrs = {k: v for k, v in attrs.items()}
            if "linestyle" not in line_attrs and "ls" not in line_attrs:
                line_attrs["linestyle"] = "-"
            ax.plot(x, y, **line_attrs)
        elif ptype == "area":
            area_attrs = {k: v for k, v in attrs.items()}
            if "alpha" not in area_attrs:
                area_attrs["alpha"] = 0.3
            ax.fill_between(x, y, **area_attrs)

    # ---- formatting ----
    ax_primary.set_xbound(0, n_ticks)
    ax_primary.set_xlabel("Tick")
    ax_primary.set_ylabel(left_ylabel)
    if left_yticks is not None:
        ax_primary.set_yticks(left_yticks)
    if left_ylim is not None:
        ax_primary.set_ylim(left_ylim)
    ax_primary.set_title(title or "Test Run Results")
    ax_primary.grid(True, alpha=0.3)

    # ---- legend (merged from all axes) ----
    ordered_handles: list = []
    ordered_labels_text: list[str] = []
    ordered_styles: list[dict[str, Any] | None] = []

    for (
        name,
        ptype,
        attrs,
        axis_key,
        label_style,
        _log_idx,
        _baseline,
    ) in expanded_specs:
        if _baseline is not None and _log_idx == _baseline:
            # Reference log excluded from the plot — no legend entry either.
            continue
        h_list, l_list = axes_by_key[axis_key].get_legend_handles_labels()
        legend_label = attrs.get("label", name)
        if legend_label in l_list:
            i = l_list.index(legend_label)
            ordered_handles.append(h_list[i])
            ordered_labels_text.append(l_list[i])
            ordered_styles.append(label_style)

    legend_reserve = 0.0
    if ordered_labels_text:
        user_legend_kwargs = dict(legend_kwargs or {})
        if "loc" in user_legend_kwargs:
            # Explicit placement requested by the caller — respect it as-is.
            merged_kwargs = {"loc": "best", **user_legend_kwargs}
        else:
            # Default: place the legend below the plot so it never sits on
            # top of the data, and reserve room at the bottom for it.
            n_entries = len(ordered_labels_text)
            n_cols = user_legend_kwargs.pop("ncol", None)
            if n_cols is None:
                # One column for up to four entries, two columns beyond that
                # (tune via legend_kwargs["ncol"]).
                n_cols = 1 if n_entries <= 4 else 2
            n_rows = -(-n_entries // n_cols)
            # Each legend row is roughly 1.6x the font size tall; add the
            # frame padding plus a small gap above it.
            row_in = plt.rcParams["font.size"] * 1.6 / 72.0
            legend_h_in = n_rows * row_in + 0.25
            fig_height_in = figsize[1] if figsize is not None else FIG_HEIGHT
            legend_reserve = min(0.5, (legend_h_in + 0.15) / fig_height_in)
            merged_kwargs = {
                # Anchor in figure coordinates so the legend sits at the
                # bottom of the page, clear of the data and axis labels.
                "loc": "lower center",
                "bbox_to_anchor": (0.5, 0.02),
                "bbox_transform": fig.transFigure,
                "ncol": n_cols,
                **user_legend_kwargs,
            }
        leg = ax_primary.legend(ordered_handles, ordered_labels_text, **merged_kwargs)
        # Apply per-label font properties via legend.get_texts()
        texts = leg.get_texts()
        for text_item, style in zip(texts, ordered_styles):
            if style is not None:
                props = text_item.get_fontproperties().copy()
                if "weight" in style:
                    props.set_weight(style["weight"])
                if "style" in style:
                    props.set_style(style["style"])
                text_item.set_fontproperties(props)

    if legend_reserve:
        fig.tight_layout(rect=[0, legend_reserve, 1, 1])
    else:
        fig.tight_layout()
    save_figure(fig, output_path, dpi=300)
    plt.close(fig)


def _extract_series(entries: list[dict[str, Any]], var_name: str) -> np.ndarray:
    """Extract a numpy array of values for *var_name* across all ticks."""
    series = []
    for entry in entries:
        # Support both {"variables": {...}} and flat dict formats
        variables = entry.get("variables", entry)
        val = variables.get(var_name)
        if val is None:
            series.append(np.nan)
        else:
            try:
                series.append(float(val))
            except (TypeError, ValueError):
                series.append(np.nan)
    return np.array(series)


def _apply_nan_breaks(
    y: np.ndarray, threshold: float | Literal["auto"] = "auto"
) -> np.ndarray:
    """Replace values in *y* with NaN where the absolute difference between
    consecutive samples exceeds *threshold*.

    Args:
        y: 1-D array of values to break.
        threshold: Absolute value for when a jump counts as discontinuous.
            ``"auto"`` uses 5 % of the data range, which works well for
            integer mode / state variables where you don't want connecting
            lines but also don't want to tune thresholds per variable.

    Returns:
        A copy of *y* with NaN inserted at discontinuity points.
    """
    result = y.copy()
    if len(result) < 2:
        return result

    if threshold == "auto":
        rng = np.nanmax(result) - np.nanmin(result)
        if rng <= 0:
            return result  # constant signal, no breaks needed
        threshold = rng * 0.05  # 5 % of data range

    diff = np.abs(np.diff(result))
    # pad with False so mask aligns (diff is one shorter than result);
    # the jump marks the *after* sample as NaN
    break_mask = np.zeros(len(result), dtype=bool)
    break_mask[1:] = diff >= threshold
    result[break_mask] = np.nan
    return result


def extract_ticktimes(entries: list[dict[str, Any]]) -> np.ndarray:
    """Extract ticktime values from a single log file.

    Args:
        entries: Parsed JSON log entries (list of dicts) - will auto-unwrap
            the {"outputs": [...], "model_info": ...} wrapper if present.

    Returns:
        numpy array of ticktime values in microseconds.
    """
    # Auto-unwrap new log format if a list was not passed directly.
    if isinstance(entries, dict) and "outputs" in entries:
        entries = entries["outputs"]

    values: list[float] = []
    for entry in entries:
        telemetry = entry.get("telemetry", entry)
        val = telemetry.get("ticktime")

        if val is None:
            continue
        values.append(float(val))

    return np.array(values)


def extract_active_states(entries: list[dict[str, Any]]) -> np.ndarray:
    """Extract activeStates values from a single log file.

    Args:
        entries: Parsed JSON log entries (list of dicts) - will auto-unwrap
            the {"outputs": [...], "model_info": ...} wrapper if present.

    Returns:
        numpy array of activeStates values (integers). Always the same length as
        the number of log entries; missing values are NaN.
    """
    # Auto-unwrap new log format if a list was not passed directly.
    if isinstance(entries, dict) and "outputs" in entries:
        entries = entries["outputs"]

    n = len(entries)
    if n == 0:
        return np.array([], dtype=float)

    values = [np.nan] * n
    for i, entry in enumerate(entries):
        telemetry = entry.get("telemetry", entry)
        val = telemetry.get("activeStates")
        if val is not None:
            values[i] = float(val)

    return np.array(values)


def plot_timings(
    log_configs: list[tuple[str | Path, str] | tuple[str | Path,]],
    output_path: str | Path = "timing_comparison.png",
) -> None:
    """Compare mean ticktime across multiple log files.

    Produces a single bar chart with one bar per file (mean ± std dev).

    Args:
        log_configs: List of ``(log_path)`` or ``(log_path, label)`` tuples.
        The optional third element is the x-axis label; when omitted it
        falls back to the file stem.
        output_path: Path (or file name) whose stem names the output files.
            The figure is saved as ``graphs/png/<stem>.png`` and
            ``graphs/pdf/<stem>.pdf``; the directory of *output_path* is
            ignored.  See :func:`save_figure`.
    """
    apply_paper_style()

    if not log_configs:
        raise ValueError(
            "log_configs must contain at least one (path, source_type) tuple."
        )

    # ---- extract timing data per file ----
    ticks_per_file = []
    labels = []
    for entry in log_configs:
        p = Path(entry[0])
        if not p.exists():
            raise FileNotFoundError(f"Log file not found: {p}")
        with open(p) as f:
            entries = json.load(f)
        if isinstance(entries, dict) and "outputs" in entries:
            entries = entries["outputs"]
        ticks = extract_ticktimes(entries)
        if len(ticks) == 0:
            raise ValueError(f"No ticktime values found in {p}.")
        ticks_per_file.append(ticks)
        labels.append(entry[1] if len(entry) > 1 else p.stem)
    fig, ax = plt.subplots(figsize=(FIG_WIDTH, FIG_HEIGHT))

    n_files = len(ticks_per_file)
    x_ticks = np.arange(n_files)

    means = [t.mean() for t in ticks_per_file]
    stds = [t.std() if len(t) > 1 else 0.0 for t in ticks_per_file]

    ax.bar(x_ticks, means, yerr=stds, capsize=4)
    for i, (m, s) in enumerate(zip(means, stds)):
        # Anchor the value label to the top of the error bar with a small
        # point-based offset so it never overlaps the error bar itself
        # (the y-axis is log-scaled, so a data-space margin is unreliable).
        ax.annotate(
            f"{m:,.4f} ms",
            xy=(i, m + s),
            xytext=(0, 5),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=12,
        )
    ax.set_xticks(x_ticks)
    # Wrap long labels so they fit the category slot at the (narrow) paper
    # figure width instead of running into each other.
    ax.set_xticklabels(
        [textwrap.fill(label, width=18) for label in labels], fontsize=10
    )
    ax.set_ylabel("Mean tick time (ms)")
    ax.set_title("Mean ticktime")
    ax.grid(True, axis="y", alpha=0.3)
    ax.set_yscale("log")
    # Leave a little headroom above the tallest error bar so its value
    # label doesn't crowd the top spine of the plot.  get_ylim returns
    # data coordinates even on a log axis, so add the margin in log10
    # space (0.1 decades ≈ 26 %).
    _, hi = ax.get_ylim()
    ax.set_ylim(top=10 ** (math.log10(hi) + 0.3))

    fig.tight_layout()
    save_figure(fig, output_path, dpi=300)
    plt.close(fig)
