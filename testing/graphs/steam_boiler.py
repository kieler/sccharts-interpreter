from log2graph import log_to_graph, plot_timings

if __name__ == "__main__":
    log_to_graph(
        "./logs/custom/steam_boiler.json",
        {
            "WaterLevel": (
                "area",
                {"color": "blue", "alpha": 0.7, "label": "Water Level"},
            ),
            "Mode": (
                "line",
                {
                    "color": "green",
                    "axis": "mode",
                    "linewidth": 3,
                    "label": "Operating Mode",
                },
            ),
            "M1": (
                "line",
                {
                    "color": "red",
                    "linewidth": 1,
                    "linestyle": "--",
                    "label": "M1, M2",
                },
            ),
            "M2": (
                "line",
                {
                    "color": "red",
                    "linewidth": 1,
                    "linestyle": "--",
                    "label": "",
                },
            ),
            "N1": (
                "line",
                {
                    "color": "orange",
                    "linewidth": 1,
                    "linestyle": "--",
                    "label": "N1, N2",
                },
            ),
            "N2": (
                "line",
                {
                    "color": "orange",
                    "linewidth": 1,
                    "linestyle": "--",
                    "label": "",
                },
            ),
        },
        "./graphs/steam_boiler.png",
        "Steam Boiler",
        legend_kwargs={
            "fontsize": 16,
            "loc": "upper left",
        },
        left_ylabel="kg (Water Level)",
        right_ylabel="Mode",
        right_yticks=[0, 1, 2, 3, 4, 5],
        left_ylim=(0, 950),
    )

    log_to_graph(
        "./logs/custom/steam_boiler_comp.json",
        {
            "WaterLevel": (
                "area",
                {"color": "blue", "alpha": 0.7, "label": "Water Level"},
            ),
            "Mode": (
                "line",
                {
                    "color": "green",
                    "axis": "mode",
                    "linewidth": 3,
                    "label": "Operating Mode",
                },
            ),
            "M1": (
                "line",
                {
                    "color": "red",
                    "linewidth": 1,
                    "linestyle": "--",
                    "label": "M1, M2",
                },
            ),
            "M2": (
                "line",
                {
                    "color": "red",
                    "linewidth": 1,
                    "linestyle": "--",
                    "label": "",
                },
            ),
            "N1": (
                "line",
                {
                    "color": "orange",
                    "linewidth": 1,
                    "linestyle": "--",
                    "label": "N1, N2",
                },
            ),
            "N2": (
                "line",
                {
                    "color": "orange",
                    "linewidth": 1,
                    "linestyle": "--",
                    "label": "",
                },
            ),
        },
        "./graphs/steam_boiler_comp.png",
        "Steam Boiler Compiled Version",
        legend_kwargs={
            "fontsize": 16,
            "loc": "upper left",
        },
        left_ylabel="kg (Water Level)",
        right_ylabel="Mode",
        right_yticks=[0, 1, 2, 3, 4, 5],
        left_ylim=(0, 950),
    )

    log_to_graph(
        "./logs/custom/steam_boiler_exp.json",
        {
            "WaterLevel": (
                "area",
                {"color": "blue", "alpha": 0.7, "label": "Water Level"},
            ),
            "Mode": (
                "line",
                {
                    "color": "green",
                    "axis": "mode",
                    "linewidth": 3,
                    "label": "Operating Mode",
                },
            ),
            "M1": (
                "line",
                {
                    "color": "red",
                    "linewidth": 1,
                    "linestyle": "--",
                    "label": "M1, M2",
                },
            ),
            "M2": (
                "line",
                {
                    "color": "red",
                    "linewidth": 1,
                    "linestyle": "--",
                    "label": "",
                },
            ),
            "N1": (
                "line",
                {
                    "color": "orange",
                    "linewidth": 1,
                    "linestyle": "--",
                    "label": "N1, N2",
                },
            ),
            "N2": (
                "line",
                {
                    "color": "orange",
                    "linewidth": 1,
                    "linestyle": "--",
                    "label": "",
                },
            ),
        },
        "./graphs/steam_boiler_exp.png",
        "Steam Boiler Expanded Version",
        legend_kwargs={
            "fontsize": 16,
            "loc": "upper left",
        },
        left_ylabel="kg (Water Level)",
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
