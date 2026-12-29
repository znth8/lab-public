import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from lab_research.audit_run import audit_run


def build_run(root, *, bad_hash=False, unknown_citation=False, status="completed"):
    excerpt = "Synthetic research evidence about evaluation methods."
    source = {
        "provider": "crossref", "source_id": "source-1", "doi": "",
        "title": "Synthetic evaluation methods", "excerpt": excerpt,
        "published": "2026-01-01", "url": "https://example.org/source-1",
        "score": 0.8, "citation_id": "E001",
        "content_sha256": "0" * 64 if bad_hash else hashlib.sha256(excerpt.encode()).hexdigest(),
    }
    report = "# Autonomous Research Report\n\n- Research ID: auto-demo\n"
    report += "\n## Evidence register\n\n[E001] Synthetic evaluation methods\n"
    if unknown_citation:
        report += "\nUnknown citation [E999].\n"
    if status == "no_evidence":
        report = "# Autonomous Research Report\n\nNo source records were retained; no conclusion can be drawn.\n"
        sources = []
    else:
        sources = [source]
    workflow = {
        "workflow_version": "1.0.0", "research_id": "auto-demo",
        "created_at": "2026-12-27T10:00:00+00:00", "status": status,
        "stop_reason": "insufficient_new_evidence",
        "config": {"max_rounds": 3, "queries_per_round": 2, "providers": ["crossref"]},
        "provider_request_upper_bound": 6,
        "rounds": [{"round": 1, "queries": ["demo query"]}],
        "total_unique_sources": len(sources), "optional_ai": "disabled",
        "files": {"report": "FINAL_REPORT.md", "evidence": "evidence.jsonl", "workflow": "workflow.json"},
        "synthesis": {"sources_retained": len(sources)},
    }
    (root / "workflow.json").write_text(json.dumps(workflow), encoding="utf-8")
    (root / "FINAL_REPORT.md").write_text(report, encoding="utf-8")
    (root / "evidence.jsonl").write_text("".join(json.dumps(item) + "\n" for item in sources), encoding="utf-8")


class ResearchRunAuditTests(unittest.TestCase):
    def make_run(self, **kwargs):
        temp = tempfile.TemporaryDirectory()
        root = Path(temp.name)
        build_run(root, **kwargs)
        self.addCleanup(temp.cleanup)
        return root

    def test_valid_run_passes(self):
        self.assertEqual(audit_run(self.make_run()), [])

    def test_hash_mismatch_is_detected(self):
        self.assertIn("E001:content_sha256_mismatch", audit_run(self.make_run(bad_hash=True)))

    def test_unknown_report_citation_is_detected(self):
        self.assertIn("report_contains_unknown_citations:E999", audit_run(self.make_run(unknown_citation=True)))

    def test_empty_run_requires_no_evidence_boundary(self):
        self.assertEqual(audit_run(self.make_run(status="no_evidence")), [])

    def test_source_count_mismatch_is_detected(self):
        root = self.make_run()
        workflow = json.loads((root / "workflow.json").read_text())
        workflow["total_unique_sources"] = 9
        (root / "workflow.json").write_text(json.dumps(workflow))
        self.assertIn("source_count_mismatch", audit_run(root))

    def test_invalid_http_source_is_detected(self):
        root = self.make_run()
        line = json.loads((root / "evidence.jsonl").read_text())
        line["url"] = "http://example.org/source-1"
        (root / "evidence.jsonl").write_text(json.dumps(line) + "\n")
        self.assertIn("E001:source_url_must_be_https", audit_run(root))

    def test_malformed_url_does_not_crash(self):
        root = self.make_run()
        line = json.loads((root / "evidence.jsonl").read_text())
        line["url"] = "https://["
        (root / "evidence.jsonl").write_text(json.dumps(line) + "\n")
        self.assertIn("E001:source_url_must_be_https", audit_run(root))

    def test_rejects_source_url_with_embedded_credentials(self):
        root = self.make_run()
        line = json.loads((root / "evidence.jsonl").read_text())
        line["url"] = "https://user:password@example.org/source"
        (root / "evidence.jsonl").write_text(json.dumps(line) + "\n")
        self.assertIn("E001:source_url_must_be_https", audit_run(root))

    def test_rejects_duplicate_json_keys_in_workflow(self):
        root = self.make_run()
        (root / "workflow.json").write_text('{"workflow_version":"1.0.0","workflow_version":"0.0.0"}')
        self.assertTrue(any("workflow.json: invalid JSON" in item for item in audit_run(root)))

    def test_rejects_symlinked_evidence_artifact(self):
        root = self.make_run()
        outside = root.parent / "external-evidence.jsonl"
        outside.write_text("")
        (root / "evidence.jsonl").unlink()
        (root / "evidence.jsonl").symlink_to(outside)
        self.assertTrue(any("evidence.jsonl" in item and "unsafe artifact" in item for item in audit_run(root)))

    def test_unhashable_provider_does_not_crash(self):
        root = self.make_run()
        line = json.loads((root / "evidence.jsonl").read_text())
        line["provider"] = {"bad": "shape"}
        (root / "evidence.jsonl").write_text(json.dumps(line) + "\n")
        self.assertIn("E001:provider_invalid", audit_run(root))

    def test_malformed_synthesis_does_not_crash(self):
        root = self.make_run()
        workflow = json.loads((root / "workflow.json").read_text())
        workflow["synthesis"] = None
        (root / "workflow.json").write_text(json.dumps(workflow))
        self.assertIn("synthesis_source_count_mismatch", audit_run(root))

    def test_duplicate_sources_are_detected(self):
        root = self.make_run()
        lines = (root / "evidence.jsonl").read_text()
        record = json.loads(lines)
        record["citation_id"] = "E002"
        workflow = json.loads((root / "workflow.json").read_text())
        workflow["total_unique_sources"] = 2
        workflow["synthesis"]["sources_retained"] = 2
        (root / "workflow.json").write_text(json.dumps(workflow))
        (root / "evidence.jsonl").write_text(lines + json.dumps(record) + "\n")
        self.assertIn("E002:duplicate_source", audit_run(root))

    def test_optional_ai_appendix_consistency(self):
        root = self.make_run()
        (root / "OPTIONAL_AI_APPENDIX.md").write_text("Unexpected")
        self.assertIn("unexpected_optional_ai_appendix", audit_run(root))

    def test_rejects_oversized_report_artifact(self):
        root = self.make_run()
        (root / "FINAL_REPORT.md").write_text("x" * (8 * 1024 * 1024 + 1))
        self.assertTrue(any("FINAL_REPORT.md" in item and "artifact_exceeds_size_limit" in item for item in audit_run(root)))

    def test_rejects_non_regular_workflow_artifact(self):
        root = self.make_run()
        (root / "workflow.json").unlink()
        (root / "workflow.json").mkdir()
        self.assertTrue(any("workflow.json" in item and "artifact_not_a_regular_file" in item for item in audit_run(root)))

    def test_missing_report_fails(self):
        root = self.make_run()
        (root / "FINAL_REPORT.md").unlink()
        self.assertTrue(any("FINAL_REPORT.md" in item for item in audit_run(root)))

    def test_missing_run_directory_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(audit_run(Path(temp) / "missing"), ["run_directory_missing_or_symlink"])


if __name__ == "__main__":
    unittest.main()
