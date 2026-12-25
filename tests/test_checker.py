import json
import unittest
from pathlib import Path

from grounded import check, split_claims, validate_result
from grounded.checker import ClaimResult

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def verdicts(reference: str, answer: str) -> list[str]:
    return [r.verdict for r in check(reference, answer).results]


class TestClaimSplitting(unittest.TestCase):
    def test_two_fact_sentence_becomes_two_claims(self):
        claims = split_claims(
            "The plan costs $12 per month and includes 100 GB of storage."
        )
        self.assertEqual(len(claims), 2)

    def test_numbers_stay_with_their_claim(self):
        claims = split_claims(
            "The plan costs $12 per month and includes 100 GB of storage."
        )
        self.assertIn("12", claims[0])
        self.assertIn("100", claims[1])

    def test_plain_and_does_not_split(self):
        claims = split_claims("It supports Hindi and English voice notes.")
        self.assertEqual(len(claims), 1)


class TestVerdicts(unittest.TestCase):
    def test_supported_quotes_evidence(self):
        report = check(
            "The plan includes 100 GB of storage.",
            "The plan includes 100 GB of storage.",
        )
        self.assertEqual(report.results[0].verdict, "supported")
        self.assertIn("100 GB", report.results[0].evidence)

    def test_plausible_but_absent_is_unsupported(self):
        # True or not in the world, the document never says it.
        self.assertEqual(
            verdicts(
                "The plan includes 100 GB of storage.",
                "The plan includes free one-to-one onboarding calls.",
            ),
            ["unsupported"],
        )

    def test_numeric_near_miss_is_contradicted(self):
        report = check(
            "Refunds are available within 30 days of purchase.",
            "You can get a refund within 45 days of purchase.",
        )
        self.assertEqual(report.results[0].verdict, "contradicted")
        self.assertIn("30", report.results[0].evidence)

    def test_word_number_mismatch_is_contradicted(self):
        self.assertEqual(
            verdicts(
                "The plan syncs across three devices.",
                "The plan syncs across five devices.",
            ),
            ["contradicted"],
        )

    def test_unit_mismatch_is_contradicted(self):
        self.assertEqual(
            verdicts(
                "Refunds are available within 30 days of purchase.",
                "Refunds are available within 30 weeks of purchase.",
            ),
            ["contradicted"],
        )

    def test_negation_trap_is_contradicted(self):
        self.assertEqual(
            verdicts(
                "Travel and accommodation are not included in the ticket price.",
                "Travel and accommodation are included in the ticket price.",
            ),
            ["contradicted"],
        )

    def test_antonym_flip_is_contradicted(self):
        self.assertEqual(
            verdicts(
                "Offline mode is excluded from the free plan.",
                "Offline mode is included in the free plan.",
            ),
            ["contradicted"],
        )

    def test_deadline_scoped_negation_is_not_a_flip(self):
        # "No refunds after 30 days" agrees with "refunds within 30 days".
        self.assertEqual(
            verdicts(
                "No refunds are given after 30 days.",
                "Refunds are available within 30 days.",
            ),
            ["supported"],
        )

    def test_paraphrase_can_be_supported(self):
        self.assertEqual(
            verdicts(
                "Refunds are available within 30 days of purchase.",
                "Customers can get their money back within 30 days of purchase.",
            ),
            ["supported"],
        )

    def test_partial_overlap_is_not_support(self):
        self.assertEqual(
            verdicts(
                "The plan includes storage.",
                "The plan includes encrypted storage for photos.",
            ),
            ["unsupported"],
        )

    def test_empty_reference_makes_everything_unsupported(self):
        report = check("", "The plan costs $12 per month. It includes storage.")
        self.assertTrue(report.results)
        self.assertTrue(all(r.verdict == "unsupported" for r in report.results))
        self.assertTrue(all(r.evidence == "" for r in report.results))

    def test_summary_counts(self):
        report = check(
            "The plan costs $12 per month.",
            "The plan costs $12 per month. It offers free onboarding calls.",
        )
        self.assertEqual(
            report.summary,
            {"claims": 2, "supported": 1, "contradicted": 0, "unsupported": 1},
        )


class TestEvidenceRule(unittest.TestCase):
    def test_supported_without_evidence_fails_validation(self):
        with self.assertRaises(ValueError):
            validate_result(
                ClaimResult("The plan is free", "supported", "", "trust me"),
                "The plan costs $12 per month.",
            )

    def test_evidence_must_be_a_quote_from_the_reference(self):
        with self.assertRaises(ValueError):
            validate_result(
                ClaimResult(
                    "The plan is free", "supported",
                    "The plan is free.", "made up span",
                ),
                "The plan costs $12 per month.",
            )

    def test_unsupported_must_not_carry_evidence(self):
        with self.assertRaises(ValueError):
            validate_result(
                ClaimResult(
                    "The plan is free", "unsupported",
                    "The plan costs $12 per month.", "wrong shape",
                ),
                "The plan costs $12 per month.",
            )


class TestExampleCases(unittest.TestCase):
    def test_all_three_examples_match_expected_verdicts(self):
        paths = sorted(EXAMPLES.glob("*.json"))
        self.assertEqual(len(paths), 3)
        for path in paths:
            case = json.loads(path.read_text(encoding="utf-8"))
            with self.subTest(case=case["name"]):
                self.assertEqual(
                    verdicts(case["reference"], case["answer"]),
                    case["expected"],
                )


if __name__ == "__main__":
    unittest.main()
