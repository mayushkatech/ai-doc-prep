"""Regression checks for automated quality reporting, without running native readers."""

import unittest

from quality.monitor import DOCUMENTS, MIB, STRATEGIES, TOKENIZERS, regressions
from quality.ocr_confidence import evaluate


class QualityMonitorTests(unittest.TestCase):
    def setUp(self):
        def readings(exact=58, missing=0, errors_flagged=7, false_flags=2):
            errors = 105 - exact - missing
            return {"labels": 105, "exact": exact, "missing": missing, "split": 0, "single_words": 105 - missing,
                    "single_word_review": {"errors": errors, "flagged": errors_flagged + false_flags,
                                           "flagged_errors": errors_flagged, "unflagged_errors": errors - errors_flagged}}

        words = readings(99, 2, 0, 0)
        self.report = {
            "extraction": {name: {"outcome": "pass"} for name in DOCUMENTS},
            "retrieval": {name: {strategy: {"hits": 11, "queries": 11} for strategy in STRATEGIES}
                          for name in TOKENIZERS},
            "ocr": {"labels": 30, "exact": 27, "missing": 0, "split": 0,
                    "stress": {"identifiers": {"threshold_only": readings(), "with_recheck": readings(errors_flagged=19)},
                               "ordinary_words": {"threshold_only": words, "with_recheck": words.copy()}},
                    "single_word_review": {"flagged": 3, "flagged_errors": 3, "unflagged_errors": 0}},
            "csv": {"10000": {"peak_bytes": 40 * MIB}, "100001": {"peak_bytes": 45 * MIB, "complete_ms": 300},
                    "ragged": {"peak_bytes": 46 * MIB, "complete_ms": 800}},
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
        group["with_recheck"]["single_word_review"].update(unflagged_errors=29, flagged_errors=18, flagged=20)
        self.assertEqual(len(list(regressions(self.report))), 1)
        group["with_recheck"]["single_word_review"].update(unflagged_errors=33, flagged_errors=14, flagged=17)
        self.assertEqual(len(list(regressions(self.report))), 2)

    def test_stress_monitor_rejects_all_missing_or_split_readings(self):
        for tokens in ([], [("a", (), 90, ()), ("b", (), 90, ())]):
            with self.subTest(tokens=tokens):
                for group in self.report["ocr"]["stress"].values():
                    for key in group:
                        group[key] = evaluate([("ab", tokens)] * 105)
                self.assertEqual(len(list(regressions(self.report))), 2)

    def test_even_matching_stress_reports_need_minimum_accuracy(self):
        for result in self.report["ocr"]["stress"]["identifiers"].values():
            result["exact"] = 57
            result["single_word_review"]["errors"] += 1
            result["single_word_review"]["unflagged_errors"] += 1
        self.assertIn("accuracy", next(regressions(self.report)))

    def test_ragged_memory_is_measured_separately(self):
        self.report["csv"]["ragged"]["peak_bytes"] = 60 * MIB
        self.assertIn("ragged", next(regressions(self.report)))
