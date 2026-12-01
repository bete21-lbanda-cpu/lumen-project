import tempfile
import unittest
from pathlib import Path

from optional_unit_parser import parse_optional_mw
from coordinator import CROP, CycleResult
from coordinator import RecognitionEngine
from batch_evaluate import metrics


class Stage2CTests(unittest.TestCase):
    def test_parser_and_result_schema(self):
        self.assertEqual(parse_optional_mw("46.77MW"), 46.77)
        self.assertEqual(parse_optional_mw(" 46.77 mw "), 46.77)
        self.assertIsNone(parse_optional_mw("46.7MW"))
        self.assertIsNone(parse_optional_mw("146.77MW"))
        self.assertEqual(CROP, (340, 310, 595, 365))
        self.assertIn("state_verified", CycleResult.__dataclass_fields__)

    def test_metrics_denominators(self):
        rows = [
            {"image_path": "a.jpg", "image_sha256": "a", "parsed_mw": "10.00", "expected_mw": "10.00"},
            {"image_path": "b.jpg", "image_sha256": "b", "parsed_mw": "11.00", "expected_mw": "10.00"},
            {"image_path": "c.jpg", "image_sha256": "c", "parsed_mw": "", "expected_mw": "10.00"},
            {"image_path": "", "image_sha256": "", "parsed_mw": "", "expected_mw": "10.00"},
        ]
        result = metrics(rows)
        self.assertEqual(result["attempted"], 4)
        self.assertEqual(result["capture_success"], 3)
        self.assertEqual(result["exact_matches"], 1)
        self.assertAlmostEqual(result["mae_accepted_mw"], 0.5)

    def test_recognition_engine_constructed_once(self):
        calls = []
        class FakeModel:
            def predict(self, **kwargs):
                calls.append(1)
                return []
        def factory(**kwargs):
            calls.append("construct")
            return FakeModel()
        engine = RecognitionEngine(factory=factory)
        self.assertEqual(engine.initializations, 1)
        self.assertEqual(calls.count("construct"), 1)


if __name__ == "__main__":
    unittest.main()
