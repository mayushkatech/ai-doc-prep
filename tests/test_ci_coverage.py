"""Required tests must have explicit success records."""
from io import StringIO
import unittest

from tools.run_ci import run


class CoverageTests(unittest.TestCase):
    def test_warnings_cannot_hide_a_pass_and_skips_cannot_supply_one(self):
        log = StringIO()

        class Sample(unittest.TestCase):
            def test_present(self):
                print("diagnostic from native OCR runtime", file=log)

            @unittest.skip("tool unavailable")
            def test_skipped(self):
                pass

            def test_bad(self):
                self.fail("intentional")

        def check(method, required):
            return run(unittest.TestSuite([Sample(method)]), [required], log)

        self.assertTrue(check("test_present", "test_present"))
        self.assertFalse(check("test_present", "test_missing"))
        self.assertFalse(check("test_skipped", "test_skipped"))
        self.assertFalse(check("test_bad", "test_bad"))
