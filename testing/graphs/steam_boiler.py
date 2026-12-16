"""Steam boiler graphs.

Produces three figures:
  1. Absolute water levels of all logs (with N/M indicator lines and Mode).
  2. Water level deviation of each log relative to a reference log.
  3. Mean tick-time comparison.
"""

from log2graph import log_to_graph, plot_timings

# Reference log for the deviation plot (index into LOGS).
BASELINE = 0

# Logs plotted across all water-level figures, in order.
LOGS = [
    "./logs/custom/steam_boiler_comp.json",
    "./logs/custom/steam_boiler.json",
    "./logs/custom/steam_boiler_exp.json",
    "./logs/custom/steam_boiler_exp_reorder.json",
]

# Per-log WaterLevel styles: (color, linestyle, label).
# Shared by both the absolute and the deviation figure.
STYLES = [
    ("blue", "-", "Compiled Simulation"),
    ("orange", (3, (1, 6)), "Custom Interpreter Version"),
    ("purple", "-", "Compiler Expanded Interpreted Version"),
    ("cyan", (0, (2, 5)), "Compiler Expanded Reordered Interpreted Version"),
]

# Shared "Operating Mode" linebreak spec for the secondary axis.
MODE = (
    "linebreak",
    {
        "break_threshold": 0.5,
        "color": "green",
        "axis": "mode",
        "linewidth": 2,
        "label": "Operating Mode",
    },
)

# Indicator lines plotted only in the absolute figure.
INDICATORS = {
    "N1": (
        "line",
        {"color": "yellow", "linewidth": 2, "linestyle": "dotted", "label": "N1, N2"},
    ),
    "N2": (
        "line",
        {"color": "yellow", "linewidth": 2, "linestyle": "dotted", "label": ""},
    ),
    "M1": (
        "line",
        {"color": "red", "linewidth": 2, "linestyle": "dotted", "label": "M1, M2"},
    ),
    "M2": (
        "line",
        {"color": "red", "linewidth": 2, "linestyle": "dotted", "label": ""},
    ),
}


def _water_level_styles(baseline: int | None = None) -> list:
    """Build the per-log WaterLevel spec, optionally as a deviation to *baseline*.

    When *baseline* is given, the reference log's entry is ``None`` (excluded
    from the plot) and every other entry gets ``"baseline": baseline``.
    """
    spec = []
    for i, (color, linestyle, label) in enumerate(STYLES):
        if baseline is not None and i == baseline:
            spec.append(None)
            continue
        attrs = {
            "color": color,
            "linestyle": linestyle,
            "linewidth": 2,
            "label": label,
        }
        if baseline is not None:
            attrs["baseline"] = baseline
        spec.append(("line", attrs))
    return spec


if __name__ == "__main__":
    legend_kwargs = {"fontsize": 12}
    figsize = (10.0, 7.0)

    log_to_graph(
        LOGS,
        {
            "WaterLevel": _water_level_styles(),
            **INDICATORS,
            "Mode": MODE,
        },
        "./graphs/steam_boiler_water_levels.png",
        "Steam Boiler",
        legend_kwargs=legend_kwargs,
        figsize=figsize,
        left_ylabel="Water Level (kg)",
        right_ylabel="Mode",
        right_yticks=[0, 1, 2, 3, 4, 5],
        left_ylim=(0, 950),
    )

    log_to_graph(
        LOGS,
        {
            "WaterLevel": _water_level_styles(BASELINE),
            "Mode": MODE,
        },
        "./graphs/steam_boiler_water_level_diff.png",
        f"Steam Boiler — Water Level Deviation (vs {STYLES[BASELINE][2]})",
        legend_kwargs=legend_kwargs,
        figsize=figsize,
        left_ylabel="Water Level Deviation (kg)",
        right_ylabel="Mode",
        right_yticks=[0, 1, 2, 3, 4, 5],
    )

    log_to_graph(
        "./logs/custom/steam_boiler_comp.json",
        {
            "WaterLevel": (
                "line",
                {
                    "color": STYLES[0][0],
                    "linewidth": 2,
                    "label": STYLES[0][2],
                },
            ),
            **INDICATORS,
            "Mode": MODE,
        },
        "./graphs/steam_boiler_water_levels_baseline.png",
        "Steam Boiler",
        legend_kwargs=legend_kwargs,
        figsize=figsize,
        left_ylabel="Water Level (kg)",
        right_ylabel="Mode",
        right_yticks=[0, 1, 2, 3, 4, 5],
        left_ylim=(0, 950),
    )

    plot_timings(
        [
            ("./logs/custom/steam_boiler.json", "Custom Expansion"),
            ("./logs/custom/steam_boiler_comp.json", "Compiled Version"),
            (
                "./logs/custom/steam_boiler_exp.json",
                "KiCo expanded version with Interpreter",
            ),
            (
                "./logs/custom/steam_boiler_exp_reorder.json",
                "KiCo expanded and reordered version with Interpreter",
            ),
        ],
        "./graphs/steam_boiler_time_comparison.png",
    )
