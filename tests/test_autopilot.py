import json
import tempfile
import unittest
from pathlib import Path
from lab_research.autopilot import AutopilotConfig, build_topic_brief, run_autonomous_research
from lab_research.engine import ResearchError, validate_brief


class FakeEngine:
    def __init__(self, config, batches):
        self.config = config
        self.batches = list(batches)
        self.calls = []

    def run(self, brief, output_root, *, allow_network=False, confirm_public_data=False):
        self.calls.append({
            "brief": brief, "output_root": output_root,
            "allow_network": allow_network, "confirm_public_data": confirm_public_data,
        })
        sources = self.batches.pop(0) if self.batches else []
        return {
            "run_dir": str(output_root / "mock-run"),
            "record": {"status": "completed" if sources else "no_results"},
            "sources": sources,
            "provider_errors": [],
        }


def source(provider, source_id, title, excerpt, score=0.8):
    return {
        "provider": provider, "source_id": source_id, "doi": "",
        "title": title, "excerpt": excerpt, "published": "2025-01-01",
        "url": "https://example.org/" + source_id, "score": score,
    }


class TopicBriefTests(unittest.TestCase):
    def test_topic_builds_complete_four_provider_brief(self):
        brief = build_topic_brief("autonomous research systems")
        self.assertEqual(brief["providers"], ["crossref", "arxiv", "semanticscholar", "wikipedia"])
        self.assertEqual(len(brief["subquestions"]), 3)
        self.assertIn("applied study", brief["research_question"])
        self.assertTrue(all("applied study" in item or "applied work" in item for item in brief["subquestions"]))
        self.assertEqual(validate_brief(brief), [])

    def test_followup_queries_target_applied_evaluation_not_standalone_reviews(self):
        from lab_research.autopilot import _followup_queries
        found = [
            source("crossref", "m1", "Applied measurement benchmark", "Evaluation metrics for applied benchmark studies."),
            source("arxiv", "m2", "Applied dataset validation", "Benchmark datasets and experimental evaluation metrics."),
        ]
        queries = _followup_queries("image classification", found, set(), 4)
        self.assertTrue(any("benchmark" in q.casefold() or "evaluation" in q.casefold() for q in queries))
        self.assertFalse(any("systematic review" in q.casefold() for q in queries))

    def test_standalone_literature_review_intents_are_routed_to_labrun(self):
        for phrase in ("systematic review", "scoping review", "literature review", "meta-analysis", "evidence synthesis"):
            with self.subTest(phrase=phrase):
                with self.assertRaisesRegex(ResearchError, "belong to LABRUN"):
                    build_topic_brief("applied image classification", f"Please perform a {phrase}.")

    def test_topic_is_required_and_bounded(self):
        with self.assertRaises(ResearchError):
            build_topic_brief(" ")
        with self.assertRaises(ResearchError):
            build_topic_brief("x" * 181)

    def test_hard_limits_are_enforced(self):
        with self.assertRaises(ResearchError):
            AutopilotConfig(max_rounds=5).validate()
        with self.assertRaises(ResearchError):
            AutopilotConfig(max_rounds=4, queries_per_round=4).validate()
        with self.assertRaises(ResearchError):
            AutopilotConfig(min_request_interval_seconds=2).validate()


class WorkflowTests(unittest.TestCase):
    def test_network_consent_required_before_engine_creation(self):
        called = []
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ResearchError):
                run_autonomous_research(
                    "research systems", Path(temp),
                    engine_factory=lambda config: called.append(True),
                )
        self.assertEqual(called, [])

    def test_autopilot_runs_rounds_and_writes_final_artifacts(self):
        first = [
            source("crossref", "s1", "Research Retrieval Augmented Framework",
                   "Retrieval augmented systems support evidence discovery and research planning."),
            source("arxiv", "s2", "Research Retrieval Augmented Methods",
                   "Retrieval augmented approaches improve traceable evidence discovery."),
        ]
        second = [
            source("crossref", "s3", "Research Workflow Evaluation",
                   "This paper evaluates research workflow quality and evaluation metrics.")
        ]
        fake = FakeEngine(None, [first, second])
        with tempfile.TemporaryDirectory() as temp:
            result = run_autonomous_research(
                "autonomous research", Path(temp),
                config=AutopilotConfig(
                    max_rounds=3, queries_per_round=2, max_results_per_provider=2,
                    max_documents=20, min_new_sources_to_continue=2, providers=("crossref",),
                ),
                allow_network=True, confirm_public_data=True,
                engine_factory=lambda config: fake,
            )
            self.assertEqual(len(fake.calls), 2)
            self.assertTrue(fake.calls[0]["allow_network"])
            self.assertTrue(fake.calls[0]["confirm_public_data"])
            self.assertTrue(any("retrieval augmented" in q for q in fake.calls[1]["brief"]["search_terms"]))
            self.assertEqual(result["workflow"]["stop_reason"], "insufficient_new_evidence")
            self.assertEqual(result["workflow"]["total_unique_sources"], 3)
            folder = Path(result["session_dir"])
            self.assertTrue((folder / "FINAL_REPORT.md").is_file())
            self.assertTrue((folder / "workflow.json").is_file())
            self.assertTrue((folder / "evidence.jsonl").is_file())
            saved = json.loads((folder / "workflow.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["optional_ai"], "disabled")
            self.assertEqual(saved["provider_request_upper_bound"], 6)
            self.assertEqual(saved["workflow_role"], "applied_research_context_scan")
            self.assertEqual(saved["standalone_literature_review_owner"], "LABRUN")
            self.assertIs(saved["formal_literature_review"], False)
            self.assertIn("# Applied Research Context Scan", result["report"])
            self.assertIn("not a standalone literature review", result["report"])

    def test_duplicates_do_not_count_as_new_sources(self):
        paper = source("crossref", "doi:10.1000/same", "A repeated research paper", "A stable abstract.")
        fake = FakeEngine(None, [[paper, paper], [paper]])
        with tempfile.TemporaryDirectory() as temp:
            result = run_autonomous_research(
                "research discovery", Path(temp),
                config=AutopilotConfig(
                    max_rounds=3, queries_per_round=1, max_results_per_provider=1,
                    max_documents=10, min_new_sources_to_continue=1, providers=("crossref",),
                ),
                allow_network=True, confirm_public_data=True,
                engine_factory=lambda config: fake,
            )
        self.assertEqual(len(fake.calls), 2)
        self.assertEqual(result["workflow"]["total_unique_sources"], 1)
        self.assertEqual(result["workflow"]["stop_reason"], "insufficient_new_evidence")

    def test_optional_ai_is_disabled_even_when_adapter_is_available(self):
        class Enhancer:
            called = False
            def enhance(self, question, evidence):
                self.called = True
                return "Supplementary model notes."
        enhancer = Enhancer()
        fake = FakeEngine(None, [[source("crossref", "s1", "Evidence source", "Research evidence.")]])
        with tempfile.TemporaryDirectory() as temp:
            result = run_autonomous_research(
                "research tools", Path(temp),
                config=AutopilotConfig(max_rounds=1, queries_per_round=1, providers=("crossref",)),
                allow_network=True, confirm_public_data=True,
                engine_factory=lambda config: fake, ai_enhancer=enhancer,
            )
            folder = Path(result["session_dir"])
            self.assertFalse(enhancer.called)
            self.assertFalse((folder / "OPTIONAL_AI_APPENDIX.md").exists())
            self.assertEqual(result["workflow"]["optional_ai"], "disabled")

    def test_optional_ai_runs_only_when_explicitly_enabled(self):
        class Enhancer:
            def enhance(self, question, evidence):
                return "Supplementary model notes."
        fake = FakeEngine(None, [[source("crossref", "s1", "Evidence source", "Research evidence.")]])
        with tempfile.TemporaryDirectory() as temp:
            result = run_autonomous_research(
                "research tools", Path(temp),
                config=AutopilotConfig(max_rounds=1, queries_per_round=1, providers=("crossref",)),
                allow_network=True, confirm_public_data=True,
                engine_factory=lambda config: fake, ai_enhancer=Enhancer(), enable_optional_ai=True,
            )
            folder = Path(result["session_dir"])
            self.assertEqual(result["workflow"]["optional_ai"], "used")
            self.assertTrue((folder / "OPTIONAL_AI_APPENDIX.md").is_file())
            self.assertTrue((folder / "FINAL_REPORT.md").is_file())

    def test_ai_flag_without_adapter_fails_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ResearchError):
                run_autonomous_research(
                    "research tools", Path(temp), allow_network=True,
                    confirm_public_data=True, enable_optional_ai=True,
                )


if __name__ == "__main__":
    unittest.main()
