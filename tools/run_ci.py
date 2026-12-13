"""Check required unittest successes independently of native library diagnostics."""
import sys
import unittest


class CoverageResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.passed = set()

    def addSuccess(self, test):
        self.passed.add(test.id().rsplit(".", 1)[-1])
        super().addSuccess(test)


def run(suite, required, stream=None):
    result = unittest.TextTestRunner(
        verbosity=2, resultclass=CoverageResult, stream=stream,
    ).run(suite)
    missing = set(required) - result.passed
    if missing:
        print("Required tests did not pass:", ", ".join(sorted(missing)), file=stream or sys.stderr)
    return result.wasSuccessful() and not missing


if __name__ == "__main__":
    sys.exit(0 if run(unittest.defaultTestLoader.discover("tests"), sys.argv[1:]) else 1)
