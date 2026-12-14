from log2graph import log_to_graph, plot_timings

if __name__ == "__main__":
    log_to_graph(
        [
            "./logs/custom/steam_boiler.json",
            "./logs/custom/steam_boiler_comp.json",
            "./logs/custom/steam_boiler_exp.json",
            "./logs/custom/steam_boiler_exp_reorder.json",
        ],
        {
            "WaterLevel": [
                (
                    "line",
                    {
                        "color": "blue",
                        "linewidth": 2,
                        "label": "Custom Interpreter Version",
                    },
                ),
                (
                    "line",
                    {
                        "color": "orange",
                        "linewidth": 2,
                        "label": "Compiled Simulation",
                    },
                ),
                (
                    "line",
                    {
                        "color": "purple",
                        "linewidth": 2,
                        "label": "Compiler Expanded Interpreted Version",
                    },
                ),
                (
                    "line",
                    {
                        "color": "cyan",
                        "linewidth": 2,
                        "linestyle": "-.",
                        "label": "Compiler Expanded Reordered Interpreted Version",
                    },
                ),
            ],
            "N1": (
                "line",
                {
                    "color": "yellow",
                    "linewidth": 2,
                    "linestyle": "dotted",
                    "label": "N1, N2",
                },
            ),
            "N2": (
                "line",
                {
                    "color": "yellow",
                    "linewidth": 2,
                    "linestyle": "dotted",
                    "label": "",
                },
            ),
            "M1": (
                "line",
                {
                    "color": "red",
                    "linewidth": 2,
                    "linestyle": "dotted",
                    "label": "M1, M2",
                },
            ),
            "M2": (
                "line",
                {
                    "color": "red",
                    "linewidth": 2,
                    "linestyle": "dotted",
                    "label": "",
                },
            ),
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
        "./graphs/steam_boiler_water_levels.png",
        "Steam Boiler",
        legend_kwargs={
            "fontsize": 12,
        },
        figsize=(10.0, 7.0),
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
        ],
        "./graphs/steam_boiler_time_comparison.png",
    )
