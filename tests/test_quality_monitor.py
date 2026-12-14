"""Regression checks for automated quality reporting, without running native readers."""

import unittest

from quality.monitor import DOCUMENTS, MIB, STRATEGIES, TOKENIZERS, regressions


class QualityMonitorTests(unittest.TestCase):
    def setUp(self):
        before = {"labels": 105, "single_word_review": {"flagged": 9, "flagged_errors": 7, "unflagged_errors": 40}}
        after = {"labels": 105, "single_word_review": {"flagged": 17, "flagged_errors": 15, "unflagged_errors": 32}}
        self.report = {
            "extraction": {name: {"outcome": "pass"} for name in DOCUMENTS},
            "retrieval": {name: {strategy: {"hits": 11, "queries": 11} for strategy in STRATEGIES}
                          for name in TOKENIZERS},
            "ocr": {"labels": 30, "exact": 27, "missing": 0, "split": 0,
                    "stress": {"identifiers": {"threshold_only": before, "with_recheck": after},
                               "ordinary_words": {"threshold_only": before, "with_recheck": before}},
                    "single_word_review": {"flagged": 3, "flagged_errors": 3, "unflagged_errors": 0}},
            "csv": {"10000": {"peak_bytes": 40 * MIB}, "100001": {"peak_bytes": 45 * MIB, "complete_ms": 300}},
        }

    def test_quality_monitor_reports_each_regression(self):
        self.assertEqual(list(regressions(self.report)), [])
        self.report["extraction"]["sales.xlsx"]["outcome"] = "skipped"
        self.report["retrieval"]["cl100k_base"]["balanced"]["hits"] = 10
        self.report["ocr"]["exact"] = 26
        self.report["ocr"]["single_word_review"]["unflagged_errors"] = 1
        self.report["csv"]["100001"].update(peak_bytes=60 * MIB, complete_ms=8500)
        self.assertEqual(len(list(regressions(self.report))), 6)

    def test_flagging_every_word_cannot_pass(self):
        self.report["ocr"]["single_word_review"]["flagged"] = 30
        self.assertIn("OCR review", next(regressions(self.report)))

    def test_ambiguous_id_monitor_requires_improvement_without_extra_false_alarms(self):
        group = self.report["ocr"]["stress"]["identifiers"]
        group["with_recheck"]["single_word_review"].update(unflagged_errors=40, flagged=18)
        self.assertEqual(len(list(regressions(self.report))), 2)
