import json
import os
from pathlib import Path

from model_test_blocklist import blocked_dirs, blocklist

BASE_DIR = Path(__file__).resolve()
CONFIG_FILE = BASE_DIR.parent / "config.json"

if not CONFIG_FILE.exists():
    raise FileNotFoundError(f"Config file not found: {CONFIG_FILE}")

with open(CONFIG_FILE) as f:
    config = json.load(f)


def _discover_pairs_for_group(config_group):
    """Discover (model, ktrace, prePass) pairs for a single config group."""
    model_path = Path(config_group["model_path"])
    ktraces = [f.resolve() for f in model_path.glob("**/*.ktrace")]

    results = []
    for ktrace in ktraces:
        if ktrace.name in blocklist or (
            os.path.relpath(ktrace.parent, model_path) in blocked_dirs
            or os.path.relpath(ktrace.parent.parent, model_path) in blocked_dirs
            or os.path.relpath(ktrace.parent.parent.parent, model_path) in blocked_dirs
        ):
            continue

        name = str(ktrace)[:-7]

        # For stuff where we have a model.sctx and model.1.ktrace or model-a.ktrace
        if len(name) >= 2 and (name[-2] == "." or name[-2] == "-"):
            name = name[:-2]

        model = Path(name + ".sctx")

        if model.exists():
            results.append((model, ktrace, config_group.get("prePass", "")))

    return results, model_path


def _build_fixture_list(config_groups):
    """Build (model, ktrace, prePass) list and ids from a set of config groups."""
    model_trace = []
    ids = []
    for config_group in config_groups:
        traces_in_path, base_path = _discover_pairs_for_group(config_group)
        if traces_in_path:
            ids += [os.path.relpath(p[1], base_path) for p in traces_in_path]
            model_trace += traces_in_path
    return model_trace, ids


def pytest_generate_tests(metafunc):
    kico_mode_only = os.environ.get("KICO_MODE_ONLY") == "1"

    # Build filtered config once (shared by both modes)
    selected_indices_str = os.environ.get("KTRACE_CONFIG")
    filtered_config = config
    if selected_indices_str is not None:
        filtered_config = [config[i] for i in map(int, selected_indices_str.split(","))]

    # --- test_model (interpreter vs ktrace or KiCo vs ktrace) ---
    # In normal mode: interpreter outputs are compared against ktrace expected values.
    # In kico mode: KiCo compiled outputs are compared against ktrace expected values.
    if "test_model" in metafunc.fixturenames:
        no_ktraces = os.environ.get("NO_KTRACES")

        if no_ktraces and not kico_mode_only:
            model_trace, ids = [], []
        elif kico_mode_only:
            model_trace = []
            ids = []
            for config_group in filtered_config:
                traces_in_path, base_path = _discover_pairs_for_group(config_group)
                if traces_in_path:
                    ids += [os.path.relpath(p[1], base_path) for p in traces_in_path]
                    # Always use empty prePass — KiCo handles references natively
                    model_trace += [(p[0], p[1], "") for p in traces_in_path]
        else:
            model_trace, ids = _build_fixture_list(filtered_config)

        metafunc.parametrize("test_model", model_trace, ids=ids)
