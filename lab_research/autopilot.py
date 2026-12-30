"""Bounded public-source context scan to support LAB Public applied studies."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Protocol

from .engine import (
    ALLOWED_PROVIDERS,
    ResearchConfig,
    ResearchEngine,
    ResearchError,
    _candidate_conflicts,
    _tokens,
    validate_brief,
)

DEFAULT_PROVIDERS = ("crossref", "arxiv", "semanticscholar", "wikipedia")
STANDALONE_REVIEW_TERMS = (
    "systematic review", "scoping review", "literature review",
    "evidence synthesis", "meta-analysis", "meta analysis",
)


class OptionalAIEnhancer(Protocol):
    def enhance(self, question: str, public_evidence: list[dict[str, Any]]) -> str:
        """Optional adapter. Receives only the public evidence records in this run."""


@dataclass(frozen=True)
class AutopilotConfig:
    max_rounds: int = 3
    queries_per_round: int = 2
    max_results_per_provider: int = 4
    max_documents: int = 60
    min_new_sources_to_continue: int = 2
    timeout_seconds: int = 18
    max_response_bytes: int = 1_000_000
    min_request_interval_seconds: float = 3.0
    providers: tuple[str, ...] = DEFAULT_PROVIDERS

    def validate(self) -> None:
        if not 1 <= self.max_rounds <= 4:
            raise ResearchError("max_rounds must be between 1 and 4.")
        if not 1 <= self.queries_per_round <= 4:
            raise ResearchError("queries_per_round must be between 1 and 4.")
        if not 1 <= self.max_results_per_provider <= 5:
            raise ResearchError("max_results_per_provider must be between 1 and 5.")
        if not 1 <= self.max_documents <= 100:
            raise ResearchError("max_documents must be between 1 and 100.")
        if not 1 <= self.min_new_sources_to_continue <= 10:
            raise ResearchError("min_new_sources_to_continue must be between 1 and 10.")
        if not self.providers or len(set(self.providers)) != len(self.providers):
            raise ResearchError("providers must be a non-empty unique list.")
        if any(provider not in ALLOWED_PROVIDERS for provider in self.providers):
            raise ResearchError("An unsupported research provider was selected.")
        if self.max_rounds * self.queries_per_round * len(self.providers) > 48:
            raise ResearchError("The run is limited to 48 provider requests.")
        ResearchConfig(
            max_queries=self.queries_per_round,
            max_results_per_provider=self.max_results_per_provider,
            max_documents=min(60, self.max_documents),
            timeout_seconds=self.timeout_seconds,
            max_response_bytes=self.max_response_bytes,
            min_request_interval_seconds=self.min_request_interval_seconds,
        ).validate()


def _slug(value: str) -> str:
    return (re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:48].strip("-") or "research-topic")


def build_topic_brief(topic: str, question: str | None = None,
                      providers: tuple[str, ...] = DEFAULT_PROVIDERS) -> dict[str, Any]:
    topic = re.sub(r"\s+", " ", topic).strip()
    if not topic or len(topic) > 180:
        raise ResearchError("Topic must contain 1 to 180 characters.")
    question = (question or "").strip() or (
        f"What public context can inform the design or evaluation of an applied study of {topic}, "
        "including prior methods, datasets, measures, reported results and limitations?"
    )
    if len(question) > 1000:
        raise ResearchError("Research question must not exceed 1000 characters.")
    request_text = f"{topic} {question}".casefold()
    if any(term in request_text for term in STANDALONE_REVIEW_TERMS):
        raise ResearchError(
            "Standalone literature/systematic/scoping reviews, meta-analyses, and evidence synthesis belong to LABRUN. "
            "LAB Public context scans support a defined applied study, experiment, simulation, analysis, or prototype."
        )
    brief = {
        "schema_version": "1.0",
        "id": "auto-" + _slug(topic),
        "title": ("Applied study context: " + topic)[:200],
        "research_question": question,
        "subquestions": [
            f"What prior methods, datasets, variables or measures can inform an applied study of {topic}?",
            f"What outcomes, evaluation measures and benchmarks are reported in applied work on {topic}?",
            f"What limitations, confounders, ethics or safety considerations should an applied study of {topic} address?",
        ],
        "search_terms": [
            topic,
            f"{topic} applied methods datasets",
            f"{topic} measurement evaluation benchmarks",
            f"{topic} applied study limitations validation",
        ],
        "providers": list(providers),
        "data_classification": ["public"],
    }
    errors = validate_brief(brief)
    if errors:
        raise ResearchError("Generated brief is invalid: " + " ".join(errors))
    return brief


def _source_key(source: dict[str, Any]) -> str:
    doi = str(source.get("doi") or "").strip().lower()
    if doi:
        return "doi:" + doi
    provider = str(source.get("provider") or "unknown")
    source_id = str(source.get("source_id") or "").strip().lower()
    if source_id:
        return provider + ":" + source_id
    title = re.sub(r"[^a-z0-9]+", " ", str(source.get("title", "")).lower()).strip()
    return "title:" + title


def _followup_queries(topic: str, sources: list[dict[str, Any]],
                      used: set[str], limit: int) -> list[str]:
    phrase_counts: Counter[str] = Counter()
    topic_tokens = _tokens(topic)
    stop = {
        "about", "after", "also", "among", "and", "are", "for", "from", "how",
        "into", "its", "more", "most", "not", "one", "our", "over", "the",
        "their", "this", "that", "then", "there", "these", "they", "through",
        "using", "was", "were", "what", "when", "where", "which", "while",
        "with", "within", "would",
    }
    for source in sources:
        words = [
            token for token in re.findall(r"[a-z0-9][a-z0-9_-]{1,}",
                (str(source.get("title", "")) + " " + str(source.get("excerpt", ""))).lower())
            if token not in stop
        ]
        local = set()
        for width in (2, 3):
            for i in range(max(0, len(words) - width + 1)):
                phrase_words = words[i:i + width]
                if topic_tokens.intersection(phrase_words):
                    continue
                phrase = " ".join(phrase_words)
                if len(phrase) >= 7:
                    local.add(phrase)
        phrase_counts.update(local)

    queries = []
    for phrase, count in sorted(phrase_counts.items(), key=lambda item: (-item[1], len(item[0]), item[0])):
        if count < 2:
            continue
        query = re.sub(r"\s+", " ", f"{topic} {phrase}").strip()[:250]
        if query.casefold() not in used:
            queries.append(query)
            used.add(query.casefold())
        if len(queries) >= limit:
            break
    for suffix in ("measurement and evaluation metrics", "datasets and benchmark tasks", "experimental validation methods", "limitations in applied evaluation"):
        if len(queries) >= limit:
            break
        query = f"{topic} {suffix}"
        if query.casefold() not in used:
            queries.append(query)
            used.add(query.casefold())
    return queries


def _dedupe(sources: list[dict[str, Any]], cap: int) -> list[dict[str, Any]]:
    unique: dict[str, dict[str, Any]] = {}
    for source in sources:
        key = _source_key(source)
        old = unique.get(key)
        if old is None or float(source.get("score", 0)) > float(old.get("score", 0)):
            unique[key] = dict(source)
    result = sorted(
        unique.values(),
        key=lambda item: (float(item.get("score", 0)), str(item.get("published") or "")),
        reverse=True,
    )[:cap]
    for i, source in enumerate(result, 1):
        source["citation_id"] = f"E{i:03d}"
        source.setdefault("content_sha256", hashlib.sha256(
            str(source.get("excerpt", "")).encode("utf-8")
        ).hexdigest())
    return result


def _coverage(subquestions: list[str], sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    output = []
    for question in subquestions:
        terms = _tokens(question)
        matched = []
        for source in sources:
            body = _tokens(f"{source.get('title', '')} {source.get('excerpt', '')}")
            if len(terms & body) / max(1, len(terms)) >= 0.22:
                matched.append(source.get("citation_id", ""))
        output.append({
            "subquestion": question,
            "matched_source_ids": matched,
            "status": "some_source_overlap" if matched else "no_clear_source_overlap",
        })
    return output


def _synthesize(brief: dict[str, Any], sources: list[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
    coverage = _coverage(brief["subquestions"], sources)
    counts: Counter[str] = Counter()
    for source in sources:
        counts.update(_tokens(f"{source.get('title', '')} {source.get('excerpt', '')}"))
    themes = [(word, count) for word, count in counts.most_common(15) if count >= 2]
    conflicts = _candidate_conflicts(sources)
    lines = [
        f"# Applied Research Context Scan — {brief['title']}", "",
        f"- Research ID: {brief['id']}",
        f"- Generated UTC: {datetime.now(timezone.utc).replace(microsecond=0).isoformat()}",
        f"- Question: {brief['research_question']}",
        f"- Unique source records: {len(sources)}", "",
        "> Preliminary public-source context scan for an applied study. This is not a systematic/scoping review, meta-analysis, peer-review assessment, consensus detector, causal inference, or proof of truth or completeness. Standalone literature-review ownership belongs to LABRUN.",
        "", "## Context signals (mechanical, not scientific synthesis)", "",
    ]
    if not sources:
        lines.append("No source records were retained; no conclusion can be drawn.")
    else:
        lines.append("The workflow groups metadata and short provider excerpts using recurring terms. These records are supporting context for study design or evaluation, not a critical review of the field. Every item below links to its original record.")
        lines += ["", "### Recurring themes"]
        for word, count in themes:
            refs = [
                source["citation_id"] for source in sources
                if word in _tokens(f"{source.get('title', '')} {source.get('excerpt', '')}")
            ][:8]
            lines.append(f"- **{word}** occurs in {count} records: " + ", ".join(f"[{ref}]" for ref in refs))
        if not themes:
            lines.append("- No repeated terms met the reporting threshold.")
        lines += ["", "### Evidence register"]
        for source in sources:
            lines += [
                f"#### [{source['citation_id']}] {source.get('title', 'Untitled')}", "",
                f"- Provider: {source.get('provider', 'unknown')}; date: {source.get('published') or 'not supplied'}",
                f"- Authors: {', '.join(source.get('authors', [])) or 'not supplied'}",
                f"- DOI: {source.get('doi') or 'not supplied'}",
                f"- URL: {source.get('url') or 'not supplied'}", "",
                source.get("excerpt") or "No abstract/extract supplied.", "",
            ]
    lines += ["", "## Study-planning coverage and evidence gaps (lexical only)", ""]
    for item in coverage:
        refs = ", ".join(f"[{ref}]" for ref in item["matched_source_ids"]) or "none"
        lines.append(f"- {item['status']}: {item['subquestion']} Supporting records: {refs}.")
    lines += ["", "## Potentially conflicting evidence", ""]
    if conflicts:
        for left, right, note in conflicts:
            lines.append(f"- [{left}] vs [{right}]: {note}")
    else:
        lines.append("No opposing-direction wording was detected; this does not establish agreement.")
    lines += [
        "", "## Mandatory source checks", "",
        "- Verify publication/version dates and read the original source.",
        "- Distinguish preprints from peer-reviewed publications.",
        "- Check methods, sample, baselines, limitations, conflicts, corrections and retractions.",
        "- Relevance and citation counts are not evidence of truth or quality.",
        "", "## Conclusion boundary", "",
        "This scan supports an applied study, experiment, simulation, analysis or prototype. It is not a standalone literature review or systematic evidence synthesis; route those deliverables to LABRUN. Matching and conflict flags are lexical screening aids, not scientific conclusions. Human review is required before consequential use.", "",
    ]
    meta = {
        "output_role": "applied_research_context_scan",
        "formal_literature_review": False,
        "standalone_literature_review_owner": "LABRUN",
        "subquestion_coverage": coverage,
        "recurring_terms": [{"term": term, "count": count} for term, count in themes],
        "potential_conflicts": [{"left": a, "right": b, "note": note} for a, b, note in conflicts],
        "sources_retained": len(sources),
    }
    return "\n".join(lines), meta


def run_autonomous_research(
    topic: str,
    output_root: Path,
    *,
    research_question: str | None = None,
    config: AutopilotConfig | None = None,
    allow_network: bool = False,
    confirm_public_data: bool = False,
    engine_factory: Callable[[ResearchConfig], Any] = ResearchEngine,
    ai_enhancer: OptionalAIEnhancer | None = None,
    enable_optional_ai: bool = False,
) -> dict[str, Any]:
    cfg = config or AutopilotConfig()
    cfg.validate()
    if not allow_network:
        raise ResearchError("Network disabled. Pass --allow-network for public-source discovery.")
    if not confirm_public_data:
        raise ResearchError("Pass --confirm-public-data only after checking the topic is public/synthetic.")
    if enable_optional_ai and ai_enhancer is None:
        raise ResearchError("Optional AI enabled without an explicitly supplied enhancer.")

    brief = build_topic_brief(topic, research_question, cfg.providers)
    now = datetime.now(timezone.utc)
    session = output_root / brief["id"] / now.strftime("%Y%m%dT%H%M%S%fZ")
    session.mkdir(parents=True, exist_ok=False)
    engine_config = ResearchConfig(
        max_queries=cfg.queries_per_round,
        max_results_per_provider=cfg.max_results_per_provider,
        max_documents=min(60, cfg.max_documents),
        timeout_seconds=cfg.timeout_seconds,
        max_response_bytes=cfg.max_response_bytes,
        min_request_interval_seconds=cfg.min_request_interval_seconds,
    )
    engine = engine_factory(engine_config)
    all_sources: list[dict[str, Any]] = []
    round_records = []
    used: set[str] = set()
    next_queries = brief["search_terms"][:cfg.queries_per_round]
    stop_reason = "maximum_rounds_reached"

    for number in range(1, cfg.max_rounds + 1):
        if not next_queries:
            stop_reason = "no_new_queries"
            break
        if len(all_sources) >= cfg.max_documents:
            stop_reason = "document_cap_reached"
            break
        used.update(query.casefold() for query in next_queries)
        round_brief = dict(brief, search_terms=next_queries)
        round_root = session / "rounds" / f"round-{number:02d}"
        round_root.mkdir(parents=True, exist_ok=True)
        result = engine.run(
            round_brief, round_root,
            allow_network=True, confirm_public_data=True,
        )
        previous = {_source_key(item) for item in all_sources}
        all_sources.extend(result.get("sources", []))
        all_sources = _dedupe(all_sources, cfg.max_documents)
        new_count = len({_source_key(item) for item in all_sources} - previous)
        round_records.append({
            "round": number,
            "queries": next_queries,
            "new_unique_sources": new_count,
            "provider_errors": result.get("provider_errors", []),
            "run_dir": result.get("run_dir"),
            "status": result.get("record", {}).get("status", "unknown"),
        })
        if len(all_sources) >= cfg.max_documents:
            stop_reason = "document_cap_reached"
            break
        if new_count < cfg.min_new_sources_to_continue:
            stop_reason = "insufficient_new_evidence"
            break
        if number == cfg.max_rounds:
            stop_reason = "maximum_rounds_reached"
            break
        next_queries = _followup_queries(topic, all_sources, used, cfg.queries_per_round)

    report, synthesis = _synthesize(brief, all_sources)
    ai_status = "disabled"
    if enable_optional_ai and ai_enhancer is not None:
        try:
            appendix = ai_enhancer.enhance(brief["research_question"], all_sources)
            if not isinstance(appendix, str) or len(appendix) > 50_000:
                raise ResearchError("Optional AI returned invalid or oversized text.")
            (session / "OPTIONAL_AI_APPENDIX.md").write_text(
                "# Optional AI Appendix\n\n" + appendix + "\n", encoding="utf-8"
            )
            ai_status = "used"
        except Exception as exc:
            ai_status = "failed: " + type(exc).__name__

    (session / "FINAL_REPORT.md").write_text(report, encoding="utf-8")
    with (session / "evidence.jsonl").open("w", encoding="utf-8") as stream:
        for source in all_sources:
            stream.write(json.dumps(source, ensure_ascii=False, sort_keys=True) + "\n")
    workflow = {
        "workflow_version": "1.0.0",
        "workflow_role": "applied_research_context_scan",
        "primary_deliverable": "supporting_context_for_applied_study_experiment_simulation_analysis_or_prototype",
        "standalone_literature_review_owner": "LABRUN",
        "formal_literature_review": False,
        "research_id": brief["id"],
        "topic": topic,
        "research_question": brief["research_question"],
        "created_at": now.isoformat(),
        "status": "completed" if all_sources else "no_evidence",
        "stop_reason": stop_reason,
        "config": {**asdict(cfg), "providers": list(cfg.providers)},
        "provider_request_upper_bound": cfg.max_rounds * cfg.queries_per_round * len(cfg.providers),
        "rounds": round_records,
        "total_unique_sources": len(all_sources),
        "optional_ai": ai_status,
        "files": {"report": "FINAL_REPORT.md", "evidence": "evidence.jsonl", "workflow": "workflow.json"},
        "synthesis": synthesis,
    }
    (session / "workflow.json").write_text(
        json.dumps(workflow, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return {"session_dir": str(session), "workflow": workflow, "sources": all_sources, "report": report}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="One-topic-in, bounded public-source context scan for an applied LAB study.")
    parser.add_argument("--topic", required=True, help="Public/synthetic topic for an applied study, experiment, simulation, analysis or prototype.")
    parser.add_argument("--question", help="Optional research question.")
    parser.add_argument("--output", type=Path, default=Path("research/runs"))
    parser.add_argument("--max-rounds", type=int, default=3)
    parser.add_argument("--queries-per-round", type=int, default=2)
    parser.add_argument("--max-documents", type=int, default=60)
    parser.add_argument("--allow-network", action="store_true")
    parser.add_argument("--confirm-public-data", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = run_autonomous_research(
            args.topic, args.output, research_question=args.question,
            config=AutopilotConfig(
                max_rounds=args.max_rounds,
                queries_per_round=args.queries_per_round,
                max_documents=args.max_documents,
            ),
            allow_network=args.allow_network,
            confirm_public_data=args.confirm_public_data,
        )
    except ResearchError as exc:
        print(f"LAB autopilot stopped safely: {exc}", file=sys.stderr)
        return 2
    work = result["workflow"]
    print(f"Role: {work['workflow_role']}")
    print(f"Status: {work['status']}")
    print(f"Sources: {work['total_unique_sources']}")
    print(f"Rounds: {len(work['rounds'])}")
    print(f"Stopped because: {work['stop_reason']}")
    print(f"Output: {result['session_dir']}")
    return 0 if work["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
