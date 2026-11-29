import unittest

from projects.alphahunter.nightly.brain.brain_config import load_brain_config
from projects.alphahunter.nightly.brain.catalysts import catalyst_score, detect_catalyst_flags, m14_catalyst_metadata
from projects.alphahunter.nightly.tests.test_brain_v2_score import _candidate


class CatalystFlagTests(unittest.TestCase):
    def test_catalyst_flags_work_with_mocked_news(self):
        candidate = _candidate("TEST", 80)
        candidate["signals"]["recent_news"] = [{"title": "Company announces product launch and partnership"}]
        flags = detect_catalyst_flags(candidate, load_brain_config())
        score, notes = catalyst_score(flags, {})
        self.assertTrue(flags["recent_product_news"])
        self.assertTrue(flags["recent_partnership_news"])
        self.assertGreater(score, 0)
        self.assertIn("recent_company_catalyst", notes)

    def test_catalyst_flags_handle_missing_news(self):
        flags = detect_catalyst_flags(_candidate("TEST", 80), load_brain_config())
        self.assertTrue(flags["catalyst_data_unavailable"])

    def test_brain_v2_can_ingest_m14_catalyst_metadata(self):
        metadata = m14_catalyst_metadata(
            {"ticker": "TEST"},
            {
                "TEST": [
                    {
                        "category": "customer_win_contract",
                        "catalyst_score_impact": 3.5,
                        "risk_score_impact": 0,
                        "title": "Test awarded contract",
                        "source_provider": "fmp",
                    }
                ]
            },
        )
        self.assertIn("customer_win_contract", metadata["catalyst_categories"])
        self.assertGreater(metadata["catalyst_score_impact"], 0)


if __name__ == "__main__":
    unittest.main()
