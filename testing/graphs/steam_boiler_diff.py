"""Steam boiler water level deviations.

Variation of steam_boiler.py: instead of the absolute water level, each log's
WaterLevel is plotted as the difference to a reference log (BASELINE).  The
reference log itself is excluded from the plot; a dashed zero line marks it.
"""

from log2graph import log_to_graph

# Index of the reference (baseline) log for the difference plot:
#   0 = Custom Interpreter Version
#   1 = Compiled Simulation
#   2 = Compiler Expanded Interpreted Version
#   3 = Compiler Expanded Reordered Interpreted Version
BASELINE = 1

LOGS = [
    "./logs/custom/steam_boiler.json",
    "./logs/custom/steam_boiler_comp.json",
    "./logs/custom/steam_boiler_exp.json",
    "./logs/custom/steam_boiler_exp_reorder.json",
]

# (color, linestyle, label) per log; the reference log is skipped automatically.
# Keeps the line styles in sync with steam_boiler.py.
STYLES = [
    ("blue", "-", "Custom Interpreter Version"),
    ("orange", "-", "Compiled Simulation"),
    ("purple", "-", "Compiler Expanded Interpreted Version"),
    ("cyan", "-.", "Compiler Expanded Reordered Interpreted Version"),
]

if __name__ == "__main__":
    log_to_graph(
        LOGS,
        {
            "WaterLevel": [
                None
                if i == BASELINE
                else (
                    "line",
                    {
                        "color": color,
                        "linestyle": linestyle,
                        "linewidth": 2,
                        "label": label,
                        "baseline": BASELINE,
                    },
                )
                for i, (color, linestyle, label) in enumerate(STYLES)
            ],
            "Mode": (
                "linebreak",
                {
                    "break_threshold": 0.5,
                    "color": "green",
                    "axis": "mode",
                    "linewidth": 2,
                    "label": "Operating Mode",
                },
            ),
        },
        "./graphs/steam_boiler_water_level_diff.png",
        f"Steam Boiler — Water Level Deviation (vs {STYLES[BASELINE][2]})",
        legend_kwargs={
            "fontsize": 12,
        },
        figsize=(10.0, 7.0),
        left_ylabel="Water Level Deviation (kg)",
        right_ylabel="Mode",
        right_yticks=[0, 1, 2, 3, 4, 5],
    )
