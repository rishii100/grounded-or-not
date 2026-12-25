import importlib.util
import unittest
from pathlib import Path

API_PATH = Path(__file__).resolve().parent.parent / "api" / "check.py"
spec = importlib.util.spec_from_file_location("api_check", API_PATH)
api_check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api_check)


class TestEvaluate(unittest.TestCase):
    def test_valid_payload_returns_verdicts(self):
        status, body = api_check.evaluate({
            "reference": "Refunds are available within 30 days of purchase.",
            "answer": "You can get a refund within 45 days of purchase. "
                      "It also offers free onboarding calls.",
        })
        self.assertEqual(status, 200)
        self.assertEqual(
            [r["verdict"] for r in body["results"]],
            ["contradicted", "unsupported"],
        )
        self.assertIn("summary_line", body)

    def test_missing_fields_are_rejected(self):
        status, body = api_check.evaluate({"reference": "Some document."})
        self.assertEqual(status, 400)
        self.assertIn("error", body)

    def test_empty_answer_is_rejected(self):
        status, _ = api_check.evaluate({"reference": "Doc.", "answer": "  "})
        self.assertEqual(status, 400)

    def test_oversized_text_is_rejected(self):
        status, _ = api_check.evaluate({
            "reference": "x" * (api_check.MAX_CHARS + 1),
            "answer": "A claim.",
        })
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()
