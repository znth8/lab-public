import json
import tempfile
import unittest
from pathlib import Path
from lab_research.engine import (
    ResearchConfig, ResearchEngine, ResearchError, _parse_arxiv,
    _parse_crossref, _parse_semanticscholar, _parse_wikipedia, build_queries, score_source, validate_brief,
)

BRIEF = {
    "id": "sample-research",
    "title": "Sample research",
    "research_question": "How do bounded research workflows collect evidence?",
    "subquestions": ["How are sources ranked?", "How is evidence stored?"],
    "search_terms": ["evidence provenance", "research workflow"],
    "providers": ["crossref", "arxiv", "wikipedia"],
    "data_classification": ["public"],
}
CROSSREF = {"message": {"items": [{
    "DOI": "10.5555/example.1",
    "title": ["Evidence Provenance in Research Workflows"],
    "author": [{"given": "Ada", "family": "Lovelace"}],
    "published": {"date-parts": [[2025, 5, 4]]},
    "URL": "https://doi.org/10.5555/example.1",
    "publisher": "Example Press",
    "container-title": ["Journal of Research Systems"],
    "abstract": "<jats:p>Evidence provenance improves traceability in reproducible research workflows.</jats:p>",
    "is-referenced-by-count": 12,
}]}}
ARXIV = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"><entry>
<id>https://arxiv.org/abs/2501.01234</id><published>2025-01-03T00:00:00Z</published>
<title>Research Workflow Evidence Collection</title>
<summary>We describe reproducible evidence collection and transparent source ranking.</summary>
<author><name>Grace Hopper</name></author></entry></feed>"""
WIKI = {"query": {"pages": [{"pageid": 42, "title": "Research",
    "extract": "Research is creative and systematic work to increase knowledge."}]}}


class BriefTests(unittest.TestCase):
    def test_valid_brief(self):
        self.assertEqual(validate_brief(BRIEF), [])

    def test_bad_id(self):
        self.assertTrue(validate_brief(dict(BRIEF, id="../x")))

    def test_paid_provider_blocked(self):
        self.assertTrue(validate_brief(dict(BRIEF, providers=["paid"])))

    def test_private_data_class_blocked(self):
        self.assertTrue(validate_brief(dict(BRIEF, data_classification=["confidential"])))

    def test_common_api_key_pattern_is_blocked(self):
        value = dict(BRIEF, search_terms=["AIza" + "A" * 30])
        self.assertTrue(any("credential" in item for item in validate_brief(value)))

    def test_duplicate_providers_are_blocked(self):
        value = dict(BRIEF, providers=["crossref", "crossref"])
        self.assertTrue(any("unique" in item for item in validate_brief(value)))

    def test_password_like_assignment_is_blocked(self):
        value = dict(BRIEF, search_terms=["password=not-a-real-secret"])
        self.assertTrue(any("credential" in item for item in validate_brief(value)))

    def test_semanticscholar_is_allowed_as_public_provider(self):
        value = dict(BRIEF, providers=["semanticscholar"])
        self.assertEqual(validate_brief(value), [])

    def test_queries_deduplicate_and_cap(self):
        brief = dict(BRIEF, search_terms=["a term", "a term", "another term"], subquestions=["question"])
        self.assertEqual(build_queries(brief, 2), ["a term", "another term"])

    def test_invalid_config(self):
        with self.assertRaises(ResearchError):
            ResearchConfig(max_documents=100).validate()

    def test_arxiv_safe_request_interval_cannot_be_lowered(self):
        with self.assertRaises(ResearchError):
            ResearchConfig(min_request_interval_seconds=2.99).validate()


class ParserTests(unittest.TestCase):
    def test_crossref(self):
        items = _parse_crossref(CROSSREF, "evidence provenance", 5, 500)
        self.assertEqual(items[0]["published"], "2025-05-04")
        self.assertEqual(items[0]["doi"], "10.5555/example.1")
        self.assertIn("traceability", items[0]["excerpt"])
        self.assertNotIn("<jats:p>", items[0]["excerpt"])
        self.assertLessEqual(len(items[0]["excerpt"].split()), 26)

    def test_arxiv_http_ids_are_upgraded_only_for_official_hosts(self):
        legacy = ARXIV.replace("https://arxiv.org/abs/", "http://arxiv.org/abs/")
        items = _parse_arxiv(legacy, "research workflow", 5, 500)
        self.assertEqual(items[0]["url"], "https://arxiv.org/abs/2501.01234")
        self.assertEqual(items[0]["domain"], "arxiv.org")

    def test_arxiv_unapproved_source_host_is_rejected(self):
        unsafe = ARXIV.replace("https://arxiv.org/abs/", "http://example.invalid/abs/")
        with self.assertRaisesRegex(ResearchError, "fixed HTTPS host allowlist"):
            _parse_arxiv(unsafe, "research workflow", 5, 500)

    def test_arxiv(self):
        items = _parse_arxiv(ARXIV, "research workflow", 5, 500)
        self.assertEqual(items[0]["published"], "2025-01-03")
        self.assertEqual(items[0]["authors"], ["Grace Hopper"])

    def test_semanticscholar(self):
        payload = {"data": [{
            "paperId": "paper-123",
            "title": "Autonomous Research Systems",
            "abstract": "Autonomous research systems support evidence discovery and source verification.",
            "authors": [{"name": "Ada Lovelace"}],
            "year": 2025,
            "publicationDate": "2025-02-03",
            "venue": "Research Systems",
            "externalIds": {"DOI": "10.1234/example"},
            "url": "https://www.semanticscholar.org/paper/paper-123",
            "citationCount": 17
        }]}
        items = _parse_semanticscholar(payload, "autonomous research", 5, 500)
        self.assertEqual(items[0]["source_id"], "paper-123")
        self.assertEqual(items[0]["doi"], "10.1234/example")
        self.assertEqual(items[0]["published"], "2025-02-03")
        self.assertEqual(items[0]["reference_count"], 17)
        self.assertLessEqual(len(items[0]["excerpt"].split()), 26)

    def test_wikipedia(self):
        items = _parse_wikipedia(WIKI, "research", 5, 500)
        self.assertEqual(items[0]["url"], "https://en.wikipedia.org/?curid=42")

    def test_bad_xml(self):
        with self.assertRaises(ResearchError):
            _parse_arxiv("<broken", "x", 1, 100)

    def test_score_prefers_relevance(self):
        src = {"provider": "crossref", "title": "Evidence provenance",
               "excerpt": "Traceable research evidence.", "url": "https://x.org", "doi": "x"}
        self.assertGreaterEqual(score_source(src, "evidence provenance"),
                                score_source(src, "quantum entanglement"))


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.responses = {
            "api.crossref.org": json.dumps(CROSSREF).encode(),
            "export.arxiv.org": ARXIV.encode(),
            "en.wikipedia.org": json.dumps(WIKI).encode(),
            "api.semanticscholar.org": json.dumps({"data": [{
                "paperId": "paper-123",
                "title": "Autonomous Research Systems",
                "abstract": "Evidence discovery with source verification and traceable research workflows.",
                "authors": [{"name": "Ada Lovelace"}],
                "year": 2025,
                "publicationDate": "2025-02-03",
                "venue": "Research Systems",
                "externalIds": {"DOI": "10.1234/example"},
                "url": "https://www.semanticscholar.org/paper/paper-123",
                "citationCount": 17,
            }]}).encode(),
        }
        self.requested = []
        def transport(url, timeout, max_bytes):
            self.requested.append(url)
            for host, value in self.responses.items():
                if host in url:
                    return value
            raise AssertionError(url)
        self.engine = ResearchEngine(
            ResearchConfig(max_queries=1, max_results_per_provider=2,
                           max_documents=10, min_request_interval_seconds=3),
            transport=transport, sleeper=lambda _: None,
        )

    def test_network_requires_explicit_opt_in(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ResearchError):
                self.engine.run(BRIEF, Path(d))
        self.assertEqual(self.requested, [])

    def test_semanticscholar_connector_uses_the_fixed_api(self):
        items = self.engine._collect_provider("semanticscholar", "autonomous research")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["source_id"], "paper-123")
        self.assertEqual(items[0]["doi"], "10.1234/example")
        self.assertIn("api.semanticscholar.org", self.requested[0])

    def test_three_provider_research_writes_report_and_evidence(self):
        brief = dict(BRIEF, search_terms=["evidence provenance"],
                     subquestions=["What is evidence provenance?"])
        with tempfile.TemporaryDirectory() as d:
            out = self.engine.run(brief, Path(d), allow_network=True, confirm_public_data=True)
            self.assertEqual(out["record"]["status"], "completed")
            self.assertEqual(out["record"]["source_count"], 3)
            self.assertEqual(len(self.requested), 3)
            p = Path(out["run_dir"])
            self.assertTrue((p / "REPORT.md").is_file())
            self.assertTrue((p / "run.json").is_file())
            lines = (p / "evidence.jsonl").read_text().splitlines()
            self.assertEqual(len(lines), 3)
            self.assertTrue(all("content_sha256" in json.loads(line) for line in lines))

    def test_provider_failure_does_not_retry_and_failures_are_throttled(self):
        calls, waits = [], []
        def fail(url, timeout, max_bytes):
            calls.append(url)
            raise ResearchError("simulated rate limit")
        engine = ResearchEngine(
            ResearchConfig(max_queries=2, max_results_per_provider=1,
                           max_documents=2, min_request_interval_seconds=3),
            transport=fail, sleeper=waits.append,
        )
        brief = dict(BRIEF, providers=["crossref"],
                     search_terms=["first public query", "second public query"],
                     subquestions=["question one", "question two"])
        with tempfile.TemporaryDirectory() as d:
            out = engine.run(brief, Path(d), allow_network=True, confirm_public_data=True)
            self.assertEqual(out["record"]["status"], "failed")
            self.assertEqual(len(calls), 2)
            self.assertEqual(len(waits), 1)


if __name__ == "__main__":
    unittest.main()
