# LAB Public Research System

The research system supports two execution styles:

1. **Research Engine:** accepts a reviewed JSON research brief and runs a bounded provider search.
2. **Autopilot:** accepts one topic, creates a brief, derives follow-up queries from retrieved public evidence, repeats within hard limits, and produces a final evidence map.

## Pipeline

1. Validate the research brief and classify query data.
2. Require explicit network permission and public/synthetic-data confirmation.
3. Build a bounded query list.
4. Query only the configured fixed providers.
5. Normalize metadata and short discovery excerpts.
6. Deduplicate records and apply a transparent lexical relevance heuristic.
7. Derive follow-up searches when sufficient new evidence is available.
8. Stop at a configured cap or low-novelty threshold.
9. Write a report, evidence records, and a machine-readable run trace.
10. Optionally audit output integrity offline.

## Default autopilot limits

- 3 rounds maximum.
- 2 queries per round.
- 4 fixed public providers.
- 24 provider requests maximum under the default configuration.
- 4 results per provider/query.
- 60 unique retained records.
- At least 3 seconds between provider requests.
- Bounded timeouts and response sizes.
- No automatic retry or quota bypass.

## Output files

Each run is written locally under `research/runs/`:
- `FINAL_REPORT.md`: themes, evidence register, coverage, gaps, and limitations.
- `evidence.jsonl`: normalized source records with URLs and excerpt hashes.
- `workflow.json`: run settings, rounds, counts, and stop reason.
- `rounds/`: per-round reports and manifests.

Runs created by the lower-level research engine include `REPORT.md`, `evidence.jsonl`, and `run.json`.

Generated run output is gitignored by default. Do not commit raw run output unless independently reviewed and deliberately selected for publication.

## What the synthesis means

The synthesis is a mechanical evidence map based on provider metadata, short excerpts, and lexical overlap. It is not a systematic review, meta-analysis, peer-review assessment, consensus detector, causal inference, or proof that retrieved sources are correct or complete.
