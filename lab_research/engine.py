"""Bounded, zero-cost, provider-independent research runner for LAB Public Edition.

The engine uses only Python's standard library. Network access is opt-in at the
CLI boundary. It sends only public/synthetic search queries to fixed public
metadata/search endpoints and writes immutable per-run evidence locally.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

ENGINE_VERSION = "1.0.0"
ALLOWED_PROVIDERS = {"crossref", "arxiv", "semanticscholar", "wikipedia"}
STOPWORDS = {
    "about", "after", "also", "among", "and", "are", "for", "from", "how",
    "into", "its", "more", "most", "not", "of", "on", "one", "or", "our",
    "out", "over", "the", "their", "this", "that", "than", "then", "there",
    "these", "they", "through", "using", "was", "were", "what", "when",
    "where", "which", "while", "with", "within", "without", "would", "your",
}
TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_-]{1,}")


class ResearchError(ValueError):
    """Raised when a research brief or execution boundary is invalid."""


@dataclass(frozen=True)
class ResearchConfig:
    max_queries: int = 8
    max_results_per_provider: int = 5
    max_documents: int = 36
    timeout_seconds: int = 18
    max_response_bytes: int = 1_000_000
    min_request_interval_seconds: float = 3.0
    excerpt_chars: int = 1800

    def validate(self) -> None:
        if not 1 <= self.max_queries <= 12:
            raise ResearchError("max_queries must be between 1 and 12.")
        if not 1 <= self.max_results_per_provider <= 10:
            raise ResearchError("max_results_per_provider must be between 1 and 10.")
        if not 1 <= self.max_documents <= 60:
            raise ResearchError("max_documents must be between 1 and 60.")
        if not 3 <= self.timeout_seconds <= 30:
            raise ResearchError("timeout_seconds must be between 3 and 30.")
        if not 10_000 <= self.max_response_bytes <= 2_000_000:
            raise ResearchError("max_response_bytes must be between 10 KB and 2 MB.")
        if not 3 <= self.min_request_interval_seconds <= 10:
            raise ResearchError("min_request_interval_seconds must be between 3 and 10 seconds.")


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _tokens(value: str) -> set[str]:
    return {token for token in TOKEN_RE.findall(value.lower()) if token not in STOPWORDS}


def _short_excerpt(value: Any, max_chars: int = 360, max_words: int = 25) -> str:
    """Keep only a short discovery snippet; link to the source for the full text."""
    text = _clean_text(value)
    words = text.split()
    clipped = " ".join(words[:max_words])
    if len(words) > max_words:
        clipped += " …"
    if len(clipped) > max_chars:
        clipped = clipped[:max_chars].rsplit(" ", 1)[0].rstrip() + " …"
    return clipped


def _date_from_parts(value: Any) -> str:
    try:
        if isinstance(value, dict):
            value = value.get("date-parts")
        parts = value[0]
        year = int(parts[0])
        month = int(parts[1]) if len(parts) > 1 else 1
        day = int(parts[2]) if len(parts) > 2 else 1
        return date_string(year, month, day)
    except (TypeError, ValueError, IndexError, KeyError):
        return ""


def date_string(year: int, month: int, day: int) -> str:
    try:
        return datetime(year, month, day, tzinfo=timezone.utc).date().isoformat()
    except ValueError:
        return ""


def validate_brief(brief: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(brief, dict):
        return ["Research brief must be a JSON object."]

    for field in ("id", "title", "research_question"):
        value = brief.get(field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{field} must be a non-empty string.")

    if isinstance(brief.get("id"), str) and not re.fullmatch(
        r"[a-z0-9]+(?:-[a-z0-9]+)*", brief["id"]
    ):
        errors.append("id must use lowercase kebab-case.")

    for field in ("subquestions", "search_terms"):
        values = brief.get(field)
        if not isinstance(values, list) or not values:
            errors.append(f"{field} must be a non-empty list.")
        elif any(not isinstance(item, str) or not item.strip() for item in values):
            errors.append(f"{field} must contain only non-empty strings.")
        elif len(values) > 12:
            errors.append(f"{field} may contain at most 12 items.")

    providers = brief.get("providers", ["crossref", "arxiv", "semanticscholar", "wikipedia"])
    if (
        not isinstance(providers, list)
        or not providers
        or any(not isinstance(item, str) or item not in ALLOWED_PROVIDERS for item in providers)
        or len(set(item for item in providers if isinstance(item, str))) != len(providers)
    ):
        errors.append("providers must be a unique, non-empty list selected from crossref, arxiv, semanticscholar, wikipedia.")

    classification = brief.get("data_classification", ["public"])
    if (
        not isinstance(classification, list)
        or not classification
        or any(not isinstance(item, str) or item not in {"public", "synthetic"} for item in classification)
        or len(set(item for item in classification if isinstance(item, str))) != len(classification)
    ):
        errors.append("data_classification must contain only unique public or synthetic values.")

    if len(str(brief.get("title", ""))) > 200:
        errors.append("title exceeds 200 characters.")
    if len(str(brief.get("research_question", ""))) > 1000:
        errors.append("research_question exceeds 1000 characters.")
    outbound_text = [brief.get("title", ""), brief.get("research_question", "")]
    for field in ("subquestions", "search_terms"):
        values = brief.get(field, [])
        if isinstance(values, list) and any(len(str(item)) > 250 for item in values):
            errors.append(f"{field} contains an item longer than 250 characters.")
        if isinstance(values, list):
            outbound_text.extend(values)
    secret_patterns = (
        r"AIza[0-9A-Za-z_-]{25,}",
        r"gh[pousr]_[A-Za-z0-9]{20,}",
        r"github_pat_[A-Za-z0-9_]{20,}",
        r"(?i)(?:api[_-]?key|access[_-]?token|password)\s*[:=]\s*[^\s]{8,}",
        r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
    )
    if any(
        re.search(pattern, str(value))
        for value in outbound_text
        for pattern in secret_patterns
    ):
        errors.append("The research brief appears to contain a credential; no query may be transmitted.")

    return errors


def build_queries(brief: dict[str, Any], max_queries: int = 8) -> list[str]:
    ordered: list[str] = []
    seen: set[str] = set()
    candidates = list(brief.get("search_terms", [])) + list(brief.get("subquestions", []))
    for value in candidates:
        query = re.sub(r"\s+", " ", str(value)).strip()
        key = query.casefold()
        if query and key not in seen:
            ordered.append(query)
            seen.add(key)
        if len(ordered) >= max_queries:
            break
    return ordered


def score_source(source: dict[str, Any], query: str) -> float:
    base = {"crossref": 0.72, "arxiv": 0.68, "wikipedia": 0.43}.get(
        source.get("provider"), 0.35
    )
    query_tokens = _tokens(query)
    document_tokens = _tokens(
        f"{source.get('title', '')} {source.get('excerpt', '')}"
    )
    overlap = len(query_tokens & document_tokens) / max(1, len(query_tokens))
    metadata_bonus = 0.04 if source.get("url") else 0.0
    identifier_bonus = 0.04 if source.get("doi") or source.get("source_id") else 0.0
    abstract_bonus = 0.04 if len(source.get("excerpt", "")) >= 180 else 0.0
    score = min(0.98, base + (0.18 * overlap) + metadata_bonus + identifier_bonus + abstract_bonus)
    return round(score, 3)


def _source_key(source: dict[str, Any]) -> str:
    doi = str(source.get("doi") or "").strip().lower()
    if doi:
        return "doi:" + doi
    source_id = str(source.get("source_id") or "").strip().lower()
    if source_id:
        return str(source.get("provider")) + ":" + source_id
    title = re.sub(r"[^a-z0-9]+", " ", str(source.get("title", "")).lower()).strip()
    return "title:" + title


def _domain(url: str) -> str:
    try:
        return urlparse(url).hostname or ""
    except ValueError:
        return ""


def _parse_crossref(message: dict[str, Any], query: str, limit: int, excerpt_chars: int) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    items = message.get("message", {}).get("items", [])
    if not isinstance(items, list):
        return found
    for item in items[:limit]:
        titles = item.get("title") or []
        title = _clean_text(titles[0] if titles else "")
        if not title:
            continue
        doi = str(item.get("DOI") or "").strip()
        url = str(item.get("URL") or (f"https://doi.org/{doi}" if doi else ""))
        excerpt = _short_excerpt(item.get("abstract") or "", max_chars=min(excerpt_chars, 360))
        date = (
            _date_from_parts(item.get("published"))
            or _date_from_parts(item.get("published-print"))
            or _date_from_parts(item.get("published-online"))
            or _date_from_parts(item.get("created", {}).get("date-parts"))
        )
        authors = []
        for author in item.get("author", [])[:5]:
            name = " ".join(filter(None, [author.get("given"), author.get("family")])).strip()
            if name:
                authors.append(name)
        found.append({
            "provider": "crossref",
            "source_id": doi or url,
            "doi": doi,
            "title": title,
            "authors": authors,
            "published": date,
            "publisher": _clean_text(item.get("publisher", "")),
            "container": _clean_text((item.get("container-title") or [""])[0]),
            "url": url,
            "domain": _domain(url),
            "excerpt": excerpt or "No abstract supplied by the metadata record.",
            "query": query,
            "reference_count": item.get("is-referenced-by-count"),
        })
    return found


def _parse_arxiv(xml_text: str, query: str, limit: int, excerpt_chars: int) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ResearchError(f"arXiv returned malformed Atom XML: {exc}") from exc
    for entry in root.findall("atom:entry", ns)[:limit]:
        title = _clean_text(entry.findtext("atom:title", default="", namespaces=ns))
        if not title:
            continue
        url = (entry.findtext("atom:id", default="", namespaces=ns) or "").strip()
        parsed_url = urlparse(url)
        if parsed_url.scheme == "http" and parsed_url.hostname in {"arxiv.org", "export.arxiv.org"}:
            url = parsed_url._replace(scheme="https").geturl()
            parsed_url = urlparse(url)
        if parsed_url.scheme != "https" or parsed_url.hostname not in {"arxiv.org", "export.arxiv.org"}:
            raise ResearchError("arXiv returned a URL outside the fixed HTTPS host allowlist.")
        published = (entry.findtext("atom:published", default="", namespaces=ns) or "")[:10]
        authors = [
            _clean_text(author.findtext("atom:name", default="", namespaces=ns))
            for author in entry.findall("atom:author", ns)[:5]
        ]
        found.append({
            "provider": "arxiv",
            "source_id": url,
            "doi": "",
            "title": title,
            "authors": [author for author in authors if author],
            "published": published,
            "publisher": "arXiv",
            "container": "arXiv preprint",
            "url": url,
            "domain": "arxiv.org",
            "excerpt": _short_excerpt(
                entry.findtext("atom:summary", default="", namespaces=ns),
                max_chars=min(excerpt_chars, 360),
            ),
            "query": query,
            "reference_count": None,
        })
    return found


def _parse_semanticscholar(payload: dict[str, Any], query: str, limit: int, excerpt_chars: int) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    papers = payload.get("data", [])
    if not isinstance(papers, list):
        return found
    for paper in papers[:limit]:
        title = _clean_text(paper.get("title", ""))
        paper_id = str(paper.get("paperId") or "").strip()
        if not title or not paper_id:
            continue
        external_ids = paper.get("externalIds") or {}
        doi = str(external_ids.get("DOI") or "").strip()
        authors = [
            _clean_text(author.get("name", ""))
            for author in (paper.get("authors") or [])[:5]
            if isinstance(author, dict)
        ]
        published = str(paper.get("publicationDate") or "")
        if not (len(published) == 10 and published[4:5] == "-" and published[7:8] == "-"):
            year = paper.get("year")
            published = f"{year}-01-01" if isinstance(year, int) and 1000 <= year <= 9999 else ""
        journal = paper.get("journal") or {}
        venue = _clean_text(journal.get("name") or paper.get("venue") or "")
        url = str(paper.get("url") or f"https://www.semanticscholar.org/paper/{paper_id}")
        found.append({
            "provider": "semanticscholar",
            "source_id": paper_id,
            "doi": doi,
            "title": title,
            "authors": [name for name in authors if name],
            "published": published,
            "publisher": "Semantic Scholar",
            "container": venue,
            "url": url,
            "domain": _domain(url),
            "excerpt": _short_excerpt(
                paper.get("abstract") or "", max_chars=min(excerpt_chars, 360)
            ),
            "query": query,
            "reference_count": paper.get("citationCount"),
        })
    return found


def _parse_wikipedia(payload: dict[str, Any], query: str, limit: int, excerpt_chars: int) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    pages = payload.get("query", {}).get("pages", [])
    if isinstance(pages, dict):
        pages = list(pages.values())
    if not isinstance(pages, list):
        return found
    for page in pages[:limit]:
        title = _clean_text(page.get("title", ""))
        pageid = page.get("pageid")
        if not title or pageid is None:
            continue
        url = "https://en.wikipedia.org/?curid=" + urllib.parse.quote(str(pageid))
        found.append({
            "provider": "wikipedia",
            "source_id": str(pageid),
            "doi": "",
            "title": title,
            "authors": [],
            "published": "",
            "publisher": "Wikimedia Foundation",
            "container": "English Wikipedia",
            "url": url,
            "domain": "en.wikipedia.org",
            "excerpt": _short_excerpt(
                page.get("extract", ""), max_chars=min(excerpt_chars, 360)
            ),
            "query": query,
            "reference_count": None,
        })
    return found


class ResearchEngine:
    """A bounded research runner with injectable transport for offline tests."""

    def __init__(
        self,
        config: ResearchConfig | None = None,
        transport: Callable[[str, int, int], bytes] | None = None,
        sleeper: Callable[[float], None] = time.sleep,
        clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self.config = config or ResearchConfig()
        self.config.validate()
        self.transport = transport or self._http_transport
        self.sleeper = sleeper
        self.clock = clock
        self._last_request_at: float | None = None
        self._cache: dict[str, bytes] = {}

    @staticmethod
    def _http_transport(url: str, timeout: int, max_bytes: int) -> bytes:
        allowed_hosts = {"api.crossref.org", "export.arxiv.org", "api.semanticscholar.org", "en.wikipedia.org"}

        class AllowedProviderRedirects(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                parsed = urlparse(newurl)
                if parsed.scheme != "https" or parsed.hostname not in allowed_hosts:
                    raise ResearchError("Research provider attempted an unapproved redirect.")
                return super().redirect_request(req, fp, code, msg, headers, newurl)

        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": "LAB-Public-Research/0.1.0 (https://github.com/znth8/lab-public)",
                "Accept": "application/json, application/atom+xml, application/xml;q=0.9, */*;q=0.1",
            },
            method="GET",
        )
        try:
            opener = urllib.request.build_opener(AllowedProviderRedirects())
            with opener.open(request, timeout=timeout) as response:
                final_host = urlparse(response.geturl()).hostname or ""
                if final_host not in allowed_hosts or urlparse(response.geturl()).scheme != "https":
                    raise ResearchError("Research provider redirected to an unapproved host.")
                data = response.read(max_bytes + 1)
        except urllib.error.HTTPError as exc:
            raise ResearchError(f"Public provider returned HTTP {exc.code}.") from exc
        except urllib.error.URLError as exc:
            raise ResearchError(f"Network request failed: {type(exc.reason).__name__}.") from exc
        if len(data) > max_bytes:
            raise ResearchError("Provider response exceeded the configured byte limit.")
        return data

    def _get(self, url: str) -> bytes:
        if url in self._cache:
            return self._cache[url]
        if self._last_request_at is not None:
            elapsed = time.monotonic() - self._last_request_at
            wait = self.config.min_request_interval_seconds - elapsed
            if wait > 0:
                self.sleeper(wait)
        # Record the attempt before I/O so failed requests are also throttled.
        self._last_request_at = time.monotonic()
        data = self.transport(
            url, self.config.timeout_seconds, self.config.max_response_bytes
        )
        if len(data) > self.config.max_response_bytes:
            raise ResearchError("Transport returned more data than the configured byte limit.")
        self._cache[url] = data
        return data

    @staticmethod
    def _crossref_url(query: str, limit: int) -> str:
        params = urllib.parse.urlencode({
            "query": query,
            "rows": str(limit),
            "select": "DOI,title,author,published,published-print,published-online,created,URL,publisher,container-title,abstract,is-referenced-by-count",
        })
        return "https://api.crossref.org/works?" + params

    @staticmethod
    def _arxiv_url(query: str, limit: int) -> str:
        tokens = [token for token in TOKEN_RE.findall(query) if token]
        if not tokens:
            tokens = [query]
        expression = " AND ".join("all:" + token for token in tokens[:8])
        params = urllib.parse.urlencode({
            "search_query": expression,
            "start": "0",
            "max_results": str(limit),
            "sortBy": "relevance",
            "sortOrder": "descending",
        })
        return "https://export.arxiv.org/api/query?" + params

    @staticmethod
    def _semanticscholar_url(query: str, limit: int) -> str:
        params = urllib.parse.urlencode({
            "query": query,
            "limit": str(limit),
            "fields": "title,abstract,authors,year,publicationDate,venue,journal,externalIds,url,citationCount",
        })
        return "https://api.semanticscholar.org/graph/v1/paper/search?" + params

    @staticmethod
    def _wikipedia_url(query: str, limit: int) -> str:
        params = urllib.parse.urlencode({
            "action": "query",
            "generator": "search",
            "gsrsearch": query,
            "gsrlimit": str(limit),
            "prop": "extracts",
            "explaintext": "1",
            "exintro": "1",
            "format": "json",
            "formatversion": "2",
        })
        return "https://en.wikipedia.org/w/api.php?" + params

    def _collect_provider(self, provider: str, query: str) -> list[dict[str, Any]]:
        limit = self.config.max_results_per_provider
        if provider == "crossref":
            data = json.loads(self._get(self._crossref_url(query, limit)).decode("utf-8"))
            return _parse_crossref(data, query, limit, self.config.excerpt_chars)
        if provider == "arxiv":
            xml_text = self._get(self._arxiv_url(query, limit)).decode("utf-8")
            return _parse_arxiv(xml_text, query, limit, self.config.excerpt_chars)
        if provider == "semanticscholar":
            data = json.loads(self._get(self._semanticscholar_url(query, limit)).decode("utf-8"))
            return _parse_semanticscholar(data, query, limit, self.config.excerpt_chars)
        if provider == "wikipedia":
            data = json.loads(self._get(self._wikipedia_url(query, limit)).decode("utf-8"))
            return _parse_wikipedia(data, query, limit, self.config.excerpt_chars)
        raise ResearchError(f"Unsupported provider: {provider}")

    def run(
        self,
        brief: dict[str, Any],
        output_root: Path,
        *,
        allow_network: bool = False,
        confirm_public_data: bool = False,
    ) -> dict[str, Any]:
        errors = validate_brief(brief)
        if errors:
            raise ResearchError("Invalid brief: " + " ".join(errors))
        if not allow_network:
            raise ResearchError("Network is disabled. Pass --allow-network to perform public-source discovery.")
        if not confirm_public_data:
            raise ResearchError("Public/synthetic query-data confirmation is required. Pass --confirm-public-data.")
        providers = brief.get("providers", ["crossref", "arxiv", "wikipedia"])
        queries = build_queries(brief, self.config.max_queries)
        if not queries:
            raise ResearchError("The brief produced no search queries.")

        now = self.clock().astimezone(timezone.utc)
        observed_at = now.replace(microsecond=0).isoformat()
        run_id = str(brief["id"])
        run_dir = output_root / run_id / now.strftime("%Y%m%dT%H%M%S%fZ")
        run_dir.mkdir(parents=True, exist_ok=False)

        raw_sources: list[dict[str, Any]] = []
        provider_errors: list[dict[str, str]] = []
        query_coverage: list[dict[str, Any]] = []

        for query in queries:
            counts: dict[str, int] = {}
            for provider in providers:
                if len(raw_sources) >= self.config.max_documents:
                    break
                try:
                    items = self._collect_provider(provider, query)
                    for source in items:
                        source["observed_at"] = observed_at
                        source["query"] = query
                        source["score"] = score_source(source, query)
                        source["content_sha256"] = hashlib.sha256(
                            source.get("excerpt", "").encode("utf-8")
                        ).hexdigest()
                        raw_sources.append(source)
                    counts[provider] = len(items)
                except (
                    ResearchError, UnicodeDecodeError, json.JSONDecodeError,
                    TimeoutError, OSError, ET.ParseError,
                ) as exc:
                    provider_errors.append({
                        "provider": provider,
                        "query": query,
                        "error": str(exc)[:500],
                    })
                    counts[provider] = 0
            query_coverage.append({"query": query, "results_by_provider": counts})

        deduped: dict[str, dict[str, Any]] = {}
        for item in raw_sources:
            key = _source_key(item)
            if key not in deduped or item["score"] > deduped[key]["score"]:
                deduped[key] = item
        sources = sorted(
            deduped.values(),
            key=lambda item: (item.get("score", 0), item.get("published", "")),
            reverse=True,
        )[: self.config.max_documents]

        for index, source in enumerate(sources, start=1):
            source["citation_id"] = f"S{index:03d}"

        report = build_report(brief, queries, sources, query_coverage, provider_errors, observed_at)
        evidence_path = run_dir / "evidence.jsonl"
        with evidence_path.open("w", encoding="utf-8") as stream:
            for source in sources:
                stream.write(json.dumps(source, ensure_ascii=False, sort_keys=True) + "\n")

        report_path = run_dir / "REPORT.md"
        report_path.write_text(report, encoding="utf-8")
        run_record = {
            "engine_version": ENGINE_VERSION,
            "research_id": run_id,
            "title": brief["title"],
            "research_question": brief["research_question"],
            "observed_at": observed_at,
            "providers": providers,
            "queries": queries,
            "config": asdict(self.config),
            "source_count": len(sources),
            "provider_error_count": len(provider_errors),
            "status": (
                "completed" if sources and not provider_errors else
                "partial" if sources else
                "failed" if provider_errors else
                "no_results"
            ),
            "files": {
                "report": "REPORT.md",
                "evidence": "evidence.jsonl",
            },
        }
        (run_dir / "run.json").write_text(
            json.dumps(run_record, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        return {
            "run_dir": str(run_dir),
            "record": run_record,
            "sources": sources,
            "provider_errors": provider_errors,
            "report": report,
        }


def _candidate_conflicts(sources: list[dict[str, Any]]) -> list[tuple[str, str, str]]:
    polarity_groups = {
        "increase": {"increase", "increased", "higher", "rise", "rising", "improve", "improved", "benefit", "positive"},
        "decrease": {"decrease", "decreased", "lower", "fall", "falling", "worsen", "worsened", "harm", "negative"},
    }
    results: list[tuple[str, str, str]] = []
    for left_index, left in enumerate(sources):
        left_tokens = _tokens(f"{left.get('title', '')} {left.get('excerpt', '')}")
        left_polarity = {
            group for group, words in polarity_groups.items() if left_tokens & words
        }
        if not left_polarity:
            continue
        for right in sources[left_index + 1:]:
            right_tokens = _tokens(f"{right.get('title', '')} {right.get('excerpt', '')}")
            right_polarity = {
                group for group, words in polarity_groups.items() if right_tokens & words
            }
            shared = len(left_tokens & right_tokens) / max(1, len(left_tokens | right_tokens))
            if shared >= 0.12 and left_polarity and right_polarity and left_polarity.isdisjoint(right_polarity):
                results.append((
                    left.get("citation_id", ""),
                    right.get("citation_id", ""),
                    "Opposing direction terms detected; manual context review required.",
                ))
    return results[:20]


def build_report(
    brief: dict[str, Any],
    queries: list[str],
    sources: list[dict[str, Any]],
    coverage: list[dict[str, Any]],
    provider_errors: list[dict[str, str]],
    observed_at: str,
) -> str:
    lines = [
        f"# Research Report — {brief['title']}",
        "",
        f"- Research ID: `{brief['id']}`",
        f"- Observed at (UTC): `{observed_at}`",
        f"- Research question: {brief['research_question']}",
        f"- Evidence sources retained: **{len(sources)}**",
        "",
        "> This is a deterministic evidence map, not a claim of exhaustive search, peer review, or final scientific truth. Search coverage depends on the selected public providers and terms. Review each source before relying on it.",
        "",
        "## Search plan",
        "",
    ]
    for index, query in enumerate(queries, start=1):
        lines.append(f"{index}. {query}")
    lines += ["", "## Coverage by query", "", "| Query | Crossref | arXiv | Semantic Scholar | Wikipedia |", "|---|---:|---:|---:|---:|"]
    for row in coverage:
        counts = row["results_by_provider"]
        lines.append(
            f"| {row['query'].replace('|', '/')} | {counts.get('crossref', 0)} | {counts.get('arxiv', 0)} | {counts.get('semanticscholar', 0)} | {counts.get('wikipedia', 0)} |"
        )

    if sources:
        lines += ["", "## Evidence register", ""]
        for source in sources:
            citation = source["citation_id"]
            lines += [
                f"### [{citation}] {source['title']}",
                "",
                f"- Provider: {source['provider']} | Evidence score: {source['score']:.3f}",
                f"- Published: {source.get('published') or 'Not supplied'}",
                f"- Publisher/container: {' / '.join(filter(None, [source.get('publisher', ''), source.get('container', '')])) or 'Not supplied'}",
                f"- Authors: {', '.join(source.get('authors', [])) or 'Not supplied'}",
                f"- DOI: {source.get('doi') or 'Not supplied'}",
                f"- URL: {source.get('url') or 'Not supplied'}",
                f"- Content SHA-256: `{source['content_sha256']}`",
                "",
                source.get("excerpt") or "No abstract/extract supplied by provider.",
                "",
            ]

        themes = Counter()
        for source in sources:
            themes.update(_tokens(f"{source.get('title', '')} {source.get('excerpt', '')}"))
        recurring = [(word, count) for word, count in themes.most_common(20) if count >= 2]
        lines += ["## Repeated terms (mechanical signal only)", ""]
        if recurring:
            lines.append(", ".join(f"`{word}` ({count})" for word, count in recurring))
        else:
            lines.append("No repeated non-stopword term occurred often enough to report.")

        conflicts = _candidate_conflicts(sources)
        lines += ["", "## Potential evidence tension", ""]
        if conflicts:
            for left, right, note in conflicts:
                lines.append(f"- [{left}] vs [{right}]: {note}")
        else:
            lines.append("No opposing-direction pattern was detected by the simple lexical scan. This does not prove that sources agree.")

    if provider_errors:
        lines += ["", "## Provider errors and limitations", ""]
        for error in provider_errors:
            lines.append(
                f"- `{error['provider']}` for “{error['query']}”: {error['error']}"
            )
    else:
        lines += ["", "## Provider errors and limitations", "", "No provider errors were recorded. This does not mean the search was exhaustive."]

    lines += [
        "",
        "## Research conclusions and next checks",
        "",
        "- The engine stores source evidence and metadata; it does not invent a narrative conclusion.",
        "- Read the cited abstracts/extracts and open the source URLs before making factual claims.",
        "- Check publication venue, method, sample, limitations, funding/conflicts and corrections/retractions where relevant.",
        "- Treat arXiv records as preprints unless peer-reviewed publication is independently established.",
        "- Run a second search with alternative terms and inspect contradictory sources before closing the research question.",
        "- Do not treat evidence score as truth, quality certification or probability.",
        "",
    ]
    return "\n".join(lines)


def load_brief(path: Path) -> dict[str, Any]:
    try:
        brief = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ResearchError(f"Cannot read a valid UTF-8 research brief: {type(exc).__name__}.") from exc
    errors = validate_brief(brief)
    if errors:
        raise ResearchError("Invalid research brief: " + " ".join(errors))
    return brief


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run bounded, zero-cost public-source LAB research.")
    parser.add_argument("--brief", type=Path, required=True, help="Path to a research brief JSON file.")
    parser.add_argument("--output", type=Path, default=Path("research/runs"), help="Local output root (gitignored).")
    parser.add_argument("--allow-network", action="store_true", help="Allow requests to the built-in public research APIs.")
    parser.add_argument("--confirm-public-data", action="store_true", help="Confirm the brief contains only public/synthetic query data.")
    parser.add_argument("--max-queries", type=int, default=8)
    parser.add_argument("--max-results", type=int, default=5)
    parser.add_argument("--max-documents", type=int, default=36)
    args = parser.parse_args(argv)

    try:
        brief = load_brief(args.brief)
        config = ResearchConfig(
            max_queries=args.max_queries,
            max_results_per_provider=args.max_results,
            max_documents=args.max_documents,
        )
        result = ResearchEngine(config=config).run(
            brief,
            args.output,
            allow_network=args.allow_network,
            confirm_public_data=args.confirm_public_data,
        )
    except ResearchError as exc:
        print(f"LAB research stopped safely: {exc}", file=sys.stderr)
        return 2

    print(f"LAB research status: {result['record']['status']}")
    print(f"Sources: {result['record']['source_count']}")
    print(f"Run output: {result['run_dir']}")
    return 0 if result["record"]["status"] in {"completed", "partial"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
