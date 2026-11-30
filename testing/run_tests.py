import argparse
import os
import sys
from pathlib import Path

import pytest


def main() -> None:
    parser = argparse.ArgumentParser(description="Run integration tests with pytest")
    _ = parser.add_argument(
        "tests",
        nargs="*",
        default=["all"],
        help='Test names (e.g. "abo ao im") or "all"',
    )
    _ = parser.add_argument(
        "--reset-exe",
        required=False,
        default=False,
        action="store_true",
        help="Recompile the EXE",
    )
    _ = parser.add_argument(
        "--reset-json",
        required=False,
        default=False,
        action="store_true",
        help="Recompile the JSON",
    )
    _ = parser.add_argument(
        "--reset-prepass",
        required=False,
        default=False,
        action="store_true",
        help="Redo the sctx to sctx prePasses",
    )
    _ = parser.add_argument(
        "--no-langium",
        required=False,
        default=False,
        action="store_true",
        help="Don't use the langium based sctx2json converter for the tests",
    )
    _ = parser.add_argument(
        "--cache-langium",
        required=False,
        default=False,
        action="store_true",
        help="Cache the sctx2json convertion results",
    )
    _ = parser.add_argument(
        "--no-ktraces",
        required=False,
        default=False,
        action="store_true",
        help="Do not execute the ktrace based tests from the provate models repository",
    )

    _ = parser.add_argument(
        "--profile",
        required=False,
        default=False,
        action="store_true",
        help="Profile the test execution",
    )

    _ = parser.add_argument(
        "--ktrace-config",
        "-c",
        action="append",
        type=int,
        help="Index of config group to use for ktrace tests (repeatable)",
    )

    _ = parser.add_argument(
        "--kico-mode",
        action="store_true",
        help="Compare KiCo compiled output against ktrace files (Just an overview, there are model which fail because the outputs are parsed wrong.)",
    )

    args, extra = parser.parse_known_args()

    if args.reset_exe:
        os.environ["FORCE_RESET_EXE"] = "1"
    if args.reset_json:
        os.environ["FORCE_RESET_JSON"] = "1"
    if args.no_langium:
        os.environ["NO_LANGIUM"] = "1"
    if args.cache_langium:
        os.environ["CACHE_LANGIUM_JSON"] = "1"
    if args.no_ktraces:
        os.environ["NO_KTRACES"] = "1"
    if args.reset_prepass:
        os.environ["FORCE_RESET_PREPASS"] = "1"
    if args.ktrace_config is not None:
        os.environ["KTRACE_CONFIG"] = ",".join(str(i) for i in args.ktrace_config)
    if args.profile:
        os.environ["PROFILE"] = "1"
    if args.kico_mode:
        os.environ["KICO_MODE_ONLY"] = "1"

    tests_dir = Path(__file__).parent / "tests"

    test_paths = []
    pytest_extra = ["-v"]

    if "all" in args.tests:
        test_paths = ["tests/"]
    else:
        for name in args.tests:
            matches = sorted(tests_dir.glob(f"*{name}*.py"))
            if not matches:
                print(f"Error: no test files matching '{name}'")
                sys.exit(1)
            test_paths.extend(str(m) for m in matches)

    sys.exit(pytest.main([*pytest_extra, *test_paths]))


if __name__ == "__main__":
    main()
