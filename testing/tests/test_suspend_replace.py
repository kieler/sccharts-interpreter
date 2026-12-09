from tests.base import TestRunner
from tests.utils import assert_subset


def test_suspend_replace():
    runnerComp = TestRunner("./models/Suspend")
    runnerInt = TestRunner("./models/SuspendSim")

    inputs = [{}, {}, {}, {}, {"I": True}, {}, {}, {"I": False}, {}, {}]

    expected = runnerComp.generate_expected(inputs, ["O"])

    assert_subset(runnerInt.run(inputs), expected)
