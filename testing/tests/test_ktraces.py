import os

import pytest

from tests.base import TestRunner, _profile_mode
from tests.utils import assert_subset, parse_ktrace


def get_output_variables(trace: dict) -> list[str]:
    """Get all unique output variable names from a ktrace (excluding reset ticks)."""
    vars_set = set()
    for out in trace["outputs"]:
        if out.get("reset"):
            continue
        vars_set.update(out.keys())
    return sorted(vars_set)


def test_model_with_ktrace(test_model: tuple[str, str, str]):
    """Compare model outputs against ktrace expected values.

    In normal mode: interpreter outputs are compared against ktrace.
    In --kico-mode: KiCo compiled outputs are compared against ktrace.
    """
    kico_mode = os.environ.get("KICO_MODE_ONLY") == "1"

    with open(test_model[1]) as f:
        ktrace = f.read()

    trace = parse_ktrace(ktrace)

    # Normal mode: interpreter vs ktrace expected values
    if not kico_mode:
        model_inputs, model_outputs = [], []
        j = 0
        for i in range(len(trace["inputs"])):
            if trace["inputs"][i] == {"reset": True}:
                model_inputs.append(trace["inputs"][j:i])
                model_outputs.append(trace["outputs"][j:i])
                j = i + 1
        model_inputs.append(trace["inputs"][j:])
        model_outputs.append(trace["outputs"][j:])

        for model_input, model_output in zip(model_inputs, model_outputs):
            runner = TestRunner(test_model[0])
            runner.prePass(test_model[2])
            output = runner.run(inputs=model_input)

            if _profile_mode():
                runner.generate_expected(model_input, [])

            expected_ouputs = [{"variables": vars} for vars in model_output]
            assert_subset(output, expected_ouputs)

    # Kico mode: KiCo compiled vs ktrace expected values
    else:
        variables = get_output_variables(trace)
        model_inputs, ktrace_outputs = [], []
        j = 0
        for i in range(len(trace["inputs"])):
            if trace["inputs"][i] == {"reset": True}:
                model_inputs.append(trace["inputs"][j:i])
                ktrace_outputs.append(trace["outputs"][j:i])
                j = i + 1
        model_inputs.append(trace["inputs"][j:])
        ktrace_outputs.append(trace["outputs"][j:])

        for model_input, expected in zip(model_inputs, ktrace_outputs):
            runner = TestRunner(test_model[0])
            # prePass is always empty in kico mode
            kico_output = runner.generate_expected(model_input, variables)

            if _profile_mode():
                runner.generate_expected(model_input, variables)

            ktrace_expected = [{"variables": vars} for vars in expected]
            assert_subset(kico_output, ktrace_expected)
