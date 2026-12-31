# LAB — Research, Experiments & Product Incubation

Part of the public research ecosystem. Focus: applied research, experiments, data and AI studies, reproducible prototypes, and product exploration. Read [Research Specialization](RESEARCH_SPECIALIZATION.md) for details.

**LAB Public Edition `0.1.0-preview`**

LAB is a portable workspace for public-source research, bounded experiments, reproducible prototypes, and early product exploration.

> This is a curated public edition. It is a curated public distribution and contains no confidential project history, integration snapshots, credentials, or private audit adapters.

## What is included

- A bounded research engine using four fixed public metadata/discovery providers.
- A bounded applied-study context scan that gathers public methods, datasets, measurements and evaluation context; standalone literature reviews and evidence synthesis belong to LABRUN.
- A strict local runner for LAB-owned public/synthetic research tasks only.
- A deterministic public-source build packager with SHA-256 manifest and short-retention CI artifact.
- Offline integrity auditing for generated research-run artifacts.
- Project, experiment, and research-brief JSON Schemas.
- Reusable project, experiment, prototype, and graduation templates.
- Offline validation and unit tests.

## Quick start

Requirements: Python 3.11 or newer. The core research engine uses only the Python standard library; no package installation is required.

Offline validation and build:

```bash
python tools/validate_lab.py
python -m unittest discover -s tests -v
python tools/build_lab.py
```

Run the local bounded runner (offline by default):

```bash
python -m lab_research.runner --task examples/research-task.public.example.json
```

Applied-study context scan (not a standalone literature review):

```bash
python -m lab_research.autopilot --topic "image classification model evaluation" --question "Which datasets, metrics and validation methods should an applied comparison study consider?" --allow-network --confirm-public-data
```

Both network flags are deliberate consent gates. Use only public or synthetic topics and query text. Research output is written under `research/runs/` and ignored by Git by default.

## Research boundaries

- Providers: Crossref, arXiv, Semantic Scholar, and Wikipedia/MediaWiki.
- Default autopilot ceiling: 3 rounds × 2 queries per round × 4 providers = at most 24 provider requests.
- Requests are sequential, rate-limited, time-bounded, size-bounded, and limited to fixed HTTPS provider hosts.
- No automatic retry, arbitrary URL crawling, API-key requirement, paid fallback, GPU, cloud runtime, or billing.
- Optional AI is disabled by default. No model provider or credential is configured in this public edition.
- Context-scan reports are preliminary study-planning inputs, not systematic reviews, meta-analyses, proof of truth, consensus, causality, peer review, or research quality. Route standalone literature reviews and evidence synthesis to LABRUN.

See [Research System](docs/RESEARCH_SYSTEM.md), [Source Connectors](docs/SOURCE_CONNECTORS.md), [Data & Privacy](docs/DATA_AND_PRIVACY.md), and [Build & Runner Policy](docs/BUILD_AND_RESOURCE_POLICY.md).

## Project workflow

Use the starter records in `templates/` and the lifecycle guide in [docs/PROJECT_LIFECYCLE.md](docs/PROJECT_LIFECYCLE.md). The validator enforces explicit scope, data classification, acceptance criteria, and a zero-cost policy in the supplied examples.

## Public-edition boundaries

This repository does not include confidential governance material, internal repository-audit code, private integration snapshots, external-provider workflows, private project data, or unpublished source history.

## License and reuse

No open-source or content license has been selected yet. Public visibility does not by itself grant permission to reuse, modify, or redistribute the source outside applicable GitHub platform functionality. Read [LICENSE_STATUS.md](LICENSE_STATUS.md) before reusing any material.

## Status

This is an early public preview. Offline validation, deterministic packaging, a bounded local runner, and public-source research tooling are included; external AI, production operation, and commercial-use permissions are not implied.

- Version: `0.1.0-preview`
- Edition: curated public distribution
- Source snapshot: curated public distribution; upstream private-source provenance is not disclosed in this public README.
- Public repository: [znth8/lab-public](https://github.com/znth8/lab-public)

## Repository-local engine contract

See [ZENITH_ENGINE.md](ZENITH_ENGINE.md) for the local execution boundary. The existing LAB research engine and runner remain authoritative; no duplicate runner was added.

## Public development and artifact-production handoff

See [DEV / FAC Research Handoff Contract](docs/DEV_FAC_RESEARCH_HANDOFF.md) for the boundary between LAB-PUBLIC research, public engine development (DEV), public artifact production (FAC), repository-local compute, and external delivery limitations.
