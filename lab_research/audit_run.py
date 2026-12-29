"""Offline integrity audit for LAB autonomous research run artifacts."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import re
import sys
from typing import Any
from urllib.parse import urlparse

ALLOWED_PROVIDERS = {"crossref", "arxiv", "semanticscholar", "wikipedia"}
STOP_REASONS = {"maximum_rounds_reached", "no_new_queries", "document_cap_reached", "insufficient_new_evidence"}
CITATION = re.compile(r"\[(E[0-9]{3})\]")
MAX_ARTIFACT_BYTES = 8 * 1024 * 1024
MAX_EVIDENCE_LINE_BYTES = 1024 * 1024


def _read_text(path: Path, limit: int = MAX_ARTIFACT_BYTES) -> str:
    """Read a bounded regular artifact without following its final symlink."""
    if path.is_symlink():
        raise OSError("artifact_missing_or_symlink")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode):
            raise OSError("artifact_not_a_regular_file")
        if info.st_size > limit:
            raise OSError("artifact_exceeds_size_limit")
        chunks = []
        remaining = limit + 1
        while remaining:
            chunk = os.read(descriptor, min(64 * 1024, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        raw = b"".join(chunks)
        if len(raw) > limit:
            raise OSError("artifact_exceeds_size_limit")
        return raw.decode("utf-8")
    finally:
        os.close(descriptor)


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_json_key")
        result[key] = value
    return result


def _reject_non_json_constant(value: str) -> None:
    raise ValueError("non_standard_json_constant")


def _load_json(path: Path) -> tuple[Any | None, str | None]:
    try:
        return json.loads(
            _read_text(path),
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_non_json_constant,
        ), None
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError, RecursionError) as exc:
        return None, f"{path.name}: invalid JSON or unsafe artifact ({type(exc).__name__}: {exc})"


def _load_jsonl(path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    records, errors = [], []
    try:
        text = _read_text(path)
    except (OSError, UnicodeError) as exc:
        return [], [f"{path.name}: unsafe artifact or invalid UTF-8 ({type(exc).__name__}: {exc})"]
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        if len(line.encode("utf-8")) > MAX_EVIDENCE_LINE_BYTES:
            errors.append(f"{path.name}:{number}: evidence line exceeds 1 MiB")
            continue
        try:
            value = json.loads(
                line,
                object_pairs_hook=_reject_duplicate_keys,
                parse_constant=_reject_non_json_constant,
            )
        except (json.JSONDecodeError, ValueError, RecursionError):
            errors.append(f"{path.name}:{number}: invalid or ambiguous JSON line")
            continue
        if not isinstance(value, dict):
            errors.append(f"{path.name}:{number}: evidence record must be an object")
            continue
        records.append(value)
    return records, errors


def _valid_source_url(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parsed = urlparse(value)
        return parsed.scheme == "https" and bool(parsed.hostname) and parsed.username is None and parsed.password is None
    except ValueError:
        return False


def audit_run(run_dir: Path) -> list[str]:
    run_dir = Path(run_dir)
    if run_dir.is_symlink() or not run_dir.is_dir():
        return ["run_directory_missing_or_symlink"]
    errors: list[str] = []
    workflow, error = _load_json(run_dir / "workflow.json")
    if error:
        return [error]
    if not isinstance(workflow, dict):
        return ["workflow.json: root must be an object"]
    try:
        report = _read_text(run_dir / "FINAL_REPORT.md")
    except (OSError, UnicodeError) as exc:
        return [f"FINAL_REPORT.md: cannot read UTF-8 ({type(exc).__name__}: {exc})"]
    sources, source_errors = _load_jsonl(run_dir / "evidence.jsonl")
    errors.extend(source_errors)

    if workflow.get("workflow_version") != "1.0.0":
        errors.append("workflow_version_invalid")
    if not isinstance(workflow.get("research_id"), str) or not workflow["research_id"]:
        errors.append("research_id_missing")
    if workflow.get("stop_reason") not in STOP_REASONS:
        errors.append("stop_reason_invalid")
    if workflow.get("status") not in {"completed", "no_evidence"}:
        errors.append("status_invalid")
    if not isinstance(workflow.get("created_at"), str) or not workflow["created_at"].endswith("+00:00"):
        errors.append("created_at_must_be_utc")
    if workflow.get("files") != {
        "report": "FINAL_REPORT.md", "evidence": "evidence.jsonl", "workflow": "workflow.json"
    }:
        errors.append("artifact_file_map_invalid")

    config = workflow.get("config")
    if not isinstance(config, dict):
        errors.append("config_missing")
        config = {}
    providers = config.get("providers")
    rounds = config.get("max_rounds")
    queries = config.get("queries_per_round")
    providers_valid = (
        isinstance(providers, list) and bool(providers)
        and all(isinstance(item, str) and item in ALLOWED_PROVIDERS for item in providers)
    )
    if not providers_valid:
        errors.append("providers_invalid")
        providers = []
    elif len(set(providers)) != len(providers):
        errors.append("providers_not_unique")
    if type(rounds) is not int or not 1 <= rounds <= 4:
        errors.append("max_rounds_invalid")
        rounds = 0
    if type(queries) is not int or not 1 <= queries <= 4:
        errors.append("queries_per_round_invalid")
        queries = 0
    expected_bound = rounds * queries * len(providers)
    if expected_bound > 48 or workflow.get("provider_request_upper_bound") != expected_bound:
        errors.append("provider_request_upper_bound_invalid")

    round_records = workflow.get("rounds")
    if not isinstance(round_records, list) or len(round_records) > rounds:
        errors.append("rounds_invalid")
        round_records = []
    for index, item in enumerate(round_records, start=1):
        if not isinstance(item, dict) or item.get("round") != index:
            errors.append("round_sequence_invalid")
            break
        if not isinstance(item.get("queries"), list) or len(item["queries"]) > queries:
            errors.append(f"round_{index}_query_count_invalid")

    if workflow.get("total_unique_sources") != len(sources):
        errors.append("source_count_mismatch")
    if workflow.get("status") == "completed" and not sources:
        errors.append("completed_run_requires_sources")
    if workflow.get("status") == "no_evidence" and sources:
        errors.append("no_evidence_run_contains_sources")

    citation_ids = []
    source_keys = set()
    for index, source in enumerate(sources, start=1):
        citation_id = source.get("citation_id")
        expected_id = f"E{index:03d}"
        if citation_id != expected_id:
            errors.append(f"citation_sequence_invalid:{expected_id}")
        if isinstance(citation_id, str):
            citation_ids.append(citation_id)
        provider = source.get("provider")
        if not isinstance(provider, str) or provider not in ALLOWED_PROVIDERS:
            errors.append(f"{expected_id}:provider_invalid")
            provider_key = "invalid-provider"
        else:
            provider_key = provider
        source_id = str(source.get("source_id") or "").strip().lower()
        doi = str(source.get("doi") or "").strip().lower()
        title = str(source.get("title") or "").strip()
        if not source_id and not doi and not title:
            errors.append(f"{expected_id}:source_identity_missing")
        key = "doi:" + doi if doi else f"{provider_key}:{source_id}" if source_id else "title:" + title.lower()
        if key in source_keys:
            errors.append(f"{expected_id}:duplicate_source")
        source_keys.add(key)
        excerpt = source.get("excerpt", "")
        if not isinstance(excerpt, str):
            errors.append(f"{expected_id}:excerpt_invalid")
            excerpt = ""
        digest = hashlib.sha256(excerpt.encode("utf-8")).hexdigest()
        if source.get("content_sha256") != digest:
            errors.append(f"{expected_id}:content_sha256_mismatch")
        if not _valid_source_url(source.get("url")):
            errors.append(f"{expected_id}:source_url_must_be_https")

    synthesis = workflow.get("synthesis")
    if not isinstance(synthesis, dict) or synthesis.get("sources_retained") != len(sources):
        errors.append("synthesis_source_count_mismatch")
    citations_in_report = set(CITATION.findall(report))
    known = set(citation_ids)
    unknown = sorted(citations_in_report - known)
    missing = sorted(known - citations_in_report)
    if unknown:
        errors.append("report_contains_unknown_citations:" + ",".join(unknown))
    if missing:
        errors.append("report_missing_source_citations:" + ",".join(missing))
    if not sources and "No source records were retained" not in report:
        errors.append("empty_run_report_boundary_missing")

    ai_status = workflow.get("optional_ai")
    appendix_path = run_dir / "OPTIONAL_AI_APPENDIX.md"
    appendix = appendix_path.exists() or appendix_path.is_symlink()
    if appendix_path.is_symlink():
        errors.append("optional_ai_appendix_symlink_not_allowed")
    if ai_status == "used" and not appendix:
        errors.append("optional_ai_appendix_missing")
    if ai_status == "disabled" and appendix:
        errors.append("unexpected_optional_ai_appendix")
    if not isinstance(ai_status, str) or not (
        ai_status in {"disabled", "used"} or ai_status.startswith("failed: ")
    ):
        errors.append("optional_ai_status_invalid")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit one saved LAB research run without network access.")
    parser.add_argument("run_directory", type=Path)
    args = parser.parse_args(argv)
    errors = audit_run(args.run_directory)
    if errors:
        print("LAB research run audit: FAIL")
        for error in errors:
            print("- " + error)
        return 1
    print("LAB research run audit: PASS (artifact integrity and evidence linkage)")
    print("This does not validate source truth, peer review, provider accuracy or research quality.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
