# LAB Public Applied Research System

The system supports two execution styles:

1. **Research Engine:** accepts a reviewed JSON brief and runs bounded public-source retrieval to supply context for an LAB-owned applied study.
2. **Applied Context Scan (Autopilot):** accepts one applied-study topic, builds a bounded context brief, derives follow-up queries about methods, datasets, measurements and evaluation, then emits a preliminary context scan.

The Applied Context Scan is a supporting input to study design, experiments, statistical analysis, simulations and prototypes. It is not a standalone literature review, systematic/scoping review, or formal evidence synthesis. LABRUN owns those review deliverables; route standalone review requests to LABRUN.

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

## Scope boundary and LABRUN handoff

The Autopilot output is a mechanical applied-study context scan based on provider metadata, short excerpts, and lexical overlap. It can help identify candidate methods, datasets, measurements, benchmarks, limitations, and questions to investigate before or during an applied study.

It is not a standalone literature review, scoping/systematic review, meta-analysis, peer-review assessment, consensus detector, causal inference, or proof that retrieved sources are correct or complete. LABRUN owns standalone literature discovery, evidence appraisal and evidence synthesis. LAB Public owns the applied study, experiment, statistical analysis, simulation, modelling, evaluation, or prototype that uses the context scan.

A context scan must not be promoted or described as a completed literature review. Every retained source requires human reading and verification before consequential use.
