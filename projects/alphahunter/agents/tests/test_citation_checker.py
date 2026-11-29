import unittest

from citation_checker import check_citations, evidence_ids_from_package
from support import default_evidence_package, default_score, default_signals


class CitationCheckerTests(unittest.TestCase):
    def test_citation_checker_validates_evidence_ids(self):
        package = default_evidence_package()
        evidence_id = next(iter(evidence_ids_from_package(package)))
        score = default_score()
        citations = [{"citation_id": "citation_1", "citation_type": "evidence", "evidence_id": evidence_id, "score_id": score["id"], "source_path": "package.json"}]
        result = check_citations(citations, package, score, default_signals(), {"backtest_name": "mock"})
        self.assertTrue(result["passed"])
        self.assertEqual(1.0, result["citation_coverage_score"])

    def test_citation_checker_detects_missing_citations(self):
        result = check_citations(
            [{"citation_id": "bad", "citation_type": "evidence", "evidence_id": "missing", "source_path": "package.json"}],
            default_evidence_package(),
            default_score(),
            default_signals(),
            {},
        )
        self.assertFalse(result["passed"])
        self.assertIn("missing evidence id", result["errors"][0])


if __name__ == "__main__":
    unittest.main()

