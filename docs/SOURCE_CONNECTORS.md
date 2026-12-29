# Public Research Source Connectors

The default research workflow uses four fixed public connectors. No connector accepts arbitrary user URLs or credentials.

## Crossref REST API

- Purpose: DOI, authors, publisher, dates, venue, and abstracts where supplied.
- Endpoint: https://api.crossref.org/works
- Authentication: public metadata requests do not require an API key.
- Caveat: metadata is not a quality or peer-review certification.
- Documentation: https://www.crossref.org/documentation/retrieve-metadata/rest-api/

## arXiv API

- Purpose: scholarly preprint discovery and abstracts.
- Endpoint: https://export.arxiv.org/api/query
- Authentication: no API key required for public API use.
- Throttle: the research engine enforces at least one request every 3 seconds.
- Caveat: an arXiv record remains a preprint unless peer-reviewed publication is verified separately.
- Documentation: https://info.arxiv.org/help/api/user-manual.html and https://info.arxiv.org/help/api/tou.html

## Semantic Scholar Academic Graph API

- Purpose: paper metadata, abstracts, authors, publication date/venue, DOI, and citation count.
- Endpoint: https://api.semanticscholar.org/graph/v1/paper/search
- Authentication: many public search endpoints are available without authentication; API keys may raise limits but are not used by the default workflow.
- Throttle: the engine uses a conservative 3-second sequential interval. The service may throttle unauthenticated traffic; errors are recorded without automatic retries.
- Caveat: citation counts and relevance rankings are not research-quality scores.
- Official overview: https://www.semanticscholar.org/product/api
- API reference: https://api.semanticscholar.org/api-docs/

## Wikipedia / MediaWiki Action API

- Purpose: vocabulary, initial topic orientation, and discovery of related concepts.
- Endpoint: https://en.wikipedia.org/w/api.php
- Authentication: public read-only queries need no credentials.
- Caveat: use as a tertiary orientation source, not as primary evidence.
- Documentation: https://www.mediawiki.org/wiki/API:Search and https://www.mediawiki.org/wiki/API:Etiquette

## Global request boundary

1. HTTPS requests go only to the four explicit provider hosts.
2. Redirects must remain HTTPS and within the provider host allowlist.
3. Requests are sequential with at least 3 seconds between HTTP attempts.
4. No retries, parallel bursts, arbitrary URL crawling, key rotation, or quota bypass.
5. Default autopilot cap: 3 rounds × 2 queries × 4 providers = at most 24 provider requests.
6. Per-request timeout, response bytes, result count, total records, and number of rounds are bounded.
7. Both network permission and public/synthetic-data confirmation are required.
8. Provider errors are recorded; the tool does not try to work around throttling.
9. Results are local and gitignored; fetched content is not pushed automatically.

Check each provider's current terms and rate limits before changing connectors.
