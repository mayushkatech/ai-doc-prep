import unittest

from quality.ocr_confidence import evaluate


def reading(text, score):
    return (text, (1, 2, 50, 18), score, ("1", "1"))


class ConfidenceDiagnosticTests(unittest.TestCase):
    def test_second_reading_flags_an_error_without_altering_raw_accuracy(self):
        token = reading("A0I1", 83.2)
        report = evaluate([("A011", [token], {token[1]}), ("book", [reading("book", 86)], set())])
        self.assertEqual((report["exact"], report["score_bins"][-1]["count"]), (1, 2))
        self.assertEqual(report["single_word_review"],
                         dict(threshold=60, flagged=1, errors=1, flagged_errors=1,
                              unflagged_errors=0, precision=1, recall=1))

    def test_review_metrics_exclude_missing_and_split_words(self):
        result = evaluate([
            ("A", [reading("A", 59.9)]),
            ("B", [reading("8", 20)]),
            ("C", [reading("C", 60)]),
            ("D", [reading("D", 80)]),
            ("5%", [reading("5", 100)]),
            ("F", []),
            ("GH", [reading("G", 98), reading("H", 99)]),
        ])
        self.assertEqual(result["exact_rate"], round(3 / 7, 4))
        self.assertEqual((result["single_words"], result["missing"], result["split"]), (5, 1, 1))
        self.assertEqual([group["count"] for group in result["score_bins"]], [2, 1, 2])
        self.assertEqual([group["exact_rate"] for group in result["score_bins"]], [.5, 1, .5])
        self.assertEqual(result["single_word_review"],
                         dict(threshold=60, flagged=2, errors=2, flagged_errors=1,
                              unflagged_errors=1, precision=.5, recall=.5))

    def test_absent_measurements_are_not_perfect_or_zero(self):
        result = evaluate([("invoice", [])])
        self.assertIsNone(result["single_word_review"]["precision"])
        self.assertIsNone(result["single_word_review"]["recall"])
        self.assertTrue(all(group["mean_score"] is None for group in result["score_bins"]))
        self.assertEqual(result["exact_rate"], 0)

    def test_invalid_scores_are_rejected(self):
        for score in (-1, 101, float("nan")):
            with self.subTest(score=score), self.assertRaises(ValueError):
                evaluate([("X", [reading("X", score)])])
