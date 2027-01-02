from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter


ROOT = Path(__file__).resolve().parents[1]
TASK = ROOT / "examples" / "open-operational-context-scan.json"
ALLOWED_PROVIDERS = {"crossref", "arxiv", "semanticscholar", "wikipedia"}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run_command(args: list[str], *, expect: int = 0) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        args,
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
        timeout=900,
    )
    if result.returncode != expect:
        raise AssertionError(
            f"LAB Public command exit mismatch: expected={expect} actual={result.returncode}; "
            f"stdout={result.stdout[-2000:]} stderr={result.stderr[-2000:]}"
        )
    return result


def main() -> None:
    task = json.loads(TASK.read_text(encoding="utf-8"))
    assert task["allow_network"] is True
    assert task["confirm_public_data"] is True
    assert task["external_ai"] is False
    assert task["maximum_cost_idr"] == 0
    assert task["max_rounds"] == 1
    assert task["queries_per_round"] == 1
    assert task["max_documents"] == 10

    with tempfile.TemporaryDirectory(prefix="open-lab-public-context-") as temp:
        output_root = Path(temp) / "research-runs"
        command = [
            sys.executable, "-m", "lab_research.autopilot",
            "--topic", task["topic"],
            "--question", task["question"],
            "--output", str(output_root),
            "--max-rounds", "1",
            "--queries-per-round", "1",
            "--max-documents", "10",
            "--allow-network",
            "--confirm-public-data",
        ]
        result = run_command(command)
        assert "Status: completed" in result.stdout, result.stdout
        workflow_files = list(output_root.rglob("workflow.json"))
        assert len(workflow_files) == 1
        session = workflow_files[0].parent
        workflow = json.loads(workflow_files[0].read_text(encoding="utf-8"))
        assert workflow["workflow_role"] == "applied_research_context_scan"
        assert workflow["formal_literature_review"] is False
        assert workflow["standalone_literature_review_owner"] == "LABRUN"
        assert workflow["status"] == "completed"
        assert workflow["provider_request_upper_bound"] == 4
        assert len(workflow["rounds"]) == 1
        assert len(workflow["rounds"][0]["queries"]) == 1
        assert workflow["config"]["max_rounds"] == 1
        assert workflow["config"]["queries_per_round"] == 1
        assert workflow["config"]["providers"] == [
            "crossref", "arxiv", "semanticscholar", "wikipedia"
        ]

        audit = run_command([
            sys.executable, "-m", "lab_research.audit_run", str(session)
        ])
        assert "LAB research run audit: PASS" in audit.stdout

        evidence_lines = [
            line for line in (session / "evidence.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        records = [json.loads(line) for line in evidence_lines]
        assert 1 <= len(records) <= 10
        providers = Counter()
        source_hashes = {}
        for item in records:
            provider = item["provider"]
            assert provider in ALLOWED_PROVIDERS
            assert item["url"].startswith("https://")
            assert item["citation_id"]
            excerpt = item.get("excerpt", "")
            digest = sha256(excerpt.encode("utf-8"))
            assert digest == item["content_sha256"]
            providers[provider] += 1
            source_hashes[item["citation_id"]] = digest
        assert len(records) == workflow["total_unique_sources"]

        evidence_dir = ROOT / "dist" / "open-lab-public-context-acceptance"
        evidence_dir.mkdir(parents=True, exist_ok=True)
        archive_path = evidence_dir / "applied-context-scan.zip"
        source_files = ["FINAL_REPORT.md", "evidence.jsonl", "workflow.json"]
        file_entries = []
        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name in source_files:
                data = (session / name).read_bytes()
                archive.writestr(name, data)
                file_entries.append({
                    "path": name,
                    "size_bytes": len(data),
                    "sha256": sha256(data),
                })
        with zipfile.ZipFile(archive_path, "r") as archive:
            assert sorted(archive.namelist()) == sorted(source_files)
            for item in file_entries:
                data = archive.read(item["path"])
                assert len(data) == item["size_bytes"]
                assert sha256(data) == item["sha256"]

        first_round = workflow["rounds"][0]
        provider_errors = first_round.get("provider_errors", [])
        evidence = {
            "schema_version": 1,
            "evidence_type": "open-lab-public-live-context-scan",
            "repository": os.environ.get("GITHUB_REPOSITORY", "local"),
            "commit": os.environ.get("GITHUB_SHA", "local"),
            "workflow": os.environ.get("GITHUB_WORKFLOW", "local"),
            "run_id": int(os.environ.get("GITHUB_RUN_ID", "0")),
            "research_id": workflow["research_id"],
            "topic": task["topic"],
            "research_question": task["question"],
            "network_consent": task["allow_network"],
            "public_data_consent": task["confirm_public_data"],
            "external_ai": task["external_ai"],
            "maximum_cost_idr": task["maximum_cost_idr"],
            "provider_request_upper_bound": workflow["provider_request_upper_bound"],
            "actual_evidence_records": len(records),
            "provider_counts": dict(sorted(providers.items())),
            "provider_error_count": len(provider_errors),
            "source_record_content_hashes": source_hashes,
            "workflow_status": workflow["status"],
            "audit_status": "PASS",
            "package_zip_sha256": sha256(archive_path.read_bytes()),
            "zip_readback": "PASS",
            "external_intake_enabled": False,
            "dispatch_enabled": False,
        }
        evidence_path = evidence_dir / "execution-evidence.json"
        evidence_path.write_text(
            json.dumps(evidence, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
        package_manifest = {
            "schema_version": 1,
            "artifact_type": "lab-public-applied-context-scan",
            "repository": os.environ.get("GITHUB_REPOSITORY", "local"),
            "commit": os.environ.get("GITHUB_SHA", "local"),
            "run_id": int(os.environ.get("GITHUB_RUN_ID", "0")),
            "files": [
                {"path": archive_path.name, "size_bytes": archive_path.stat().st_size, "sha256": sha256(archive_path.read_bytes())},
                {"path": evidence_path.name, "size_bytes": evidence_path.stat().st_size, "sha256": sha256(evidence_path.read_bytes())},
            ],
        }
        manifest_path = evidence_dir / "manifest.json"
        manifest_path.write_text(
            json.dumps(package_manifest, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
        reread = json.loads(manifest_path.read_text(encoding="utf-8"))
        for item in reread["files"]:
            data = (evidence_dir / item["path"]).read_bytes()
            assert len(data) == item["size_bytes"]
            assert sha256(data) == item["sha256"]

        print(json.dumps({
            "acceptance": "PASS",
            "research_id": workflow["research_id"],
            "evidence_records": len(records),
            "provider_counts": dict(sorted(providers.items())),
            "provider_error_count": len(provider_errors),
            "request_upper_bound": workflow["provider_request_upper_bound"],
            "audit_status": "PASS",
            "package_zip_sha256": sha256(archive_path.read_bytes()),
            "evidence_manifest_readback": "PASS",
        }, sort_keys=True))


if __name__ == "__main__":
    main()
