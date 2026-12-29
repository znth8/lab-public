# Data, Privacy, and Network Safety

## Query data

External provider requests transmit research query text to the selected public provider. Use only public or synthetic information that you are authorized to disclose.

Never submit passwords, API keys, access tokens, private keys, personal identifiers, private contact information, customer or employee data, confidential project facts, unreleased source code, private repository contents, or restricted research material.

The engine checks common credential patterns, but pattern checks are not a guarantee. The operator remains responsible for reviewing the topic, question, subquestions, and search terms before enabling network access.

## Network controls

- Network is disabled by default at the execution interface.
- Both `--allow-network` and `--confirm-public-data` are required.
- Requests use only four fixed HTTPS provider hosts.
- Redirects must remain on the approved HTTPS host allowlist.
- Requests are sequential and rate-limited.
- Response size, timeout, result count, number of queries, and number of rounds are bounded.
- No automatic retries, arbitrary URL crawling, credential use, or quota bypass is implemented.

## Local output

Research reports and source records are written locally under `research/runs/`, which is gitignored by default. Review any report before sharing it. Source abstracts and excerpts remain subject to provider and publisher terms.
