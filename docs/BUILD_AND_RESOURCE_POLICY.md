# Build, Runner & Resource Policy

LAB Public Edition owns its own build and execution context. GitHub-hosted Actions runners execute this repository's validation and packaging jobs; the local LAB runner executes only bounded LAB-owned research tasks.

## Build machine

- `tools/build_lab.py` creates a deterministic ZIP bundle from an explicit public-source allowlist.
- The build excludes Git metadata, local run outputs, caches, secrets, and arbitrary workspace files.
- `build-manifest.json` records every packaged path, size, and SHA-256 digest; the archive digest is recorded separately.
- GitHub Actions validates contracts, runs tests, builds the bundle, verifies its digest, and uploads it as a short-retention workflow artifact.
- Workflow permissions are read-only. Checkout credentials are not persisted. No deployment, release publication, or external storage transfer occurs.

## Runner machine

Run a task locally with:

```bash
python -m lab_research.runner --task examples/research-task.public.example.json
```

The task envelope is strict and fail-closed:
- Only `task_type=research` is accepted.
- Data must be exactly public or synthetic.
- External AI must be false and maximum cost must be exactly IDR 0.
- Execution is capped at 3 rounds, 2 queries per round, and 60 documents.
- Output is restricted to the ignored `research/runs/` directory.
- Network access requires both `allow_network=true` and `confirm_public_data=true`; both are false in the example.
- No arbitrary shell commands, remote repository checkout, remote job intake, credentials, paid services, or background daemon are supported.

Example task is intentionally offline by default. Change the two network consent fields only when you deliberately authorize public-source requests for that run.

## Compute ownership and isolation

This is not a shared build service. LAB uses its own GitHub Actions context for LAB-owned source and its own local runner for LAB-owned research. It does not invoke Runner or LABRUN to execute LAB workloads, and it does not accept tasks from other repositories. Reusable external compute, private-source checkout, and cross-repository dispatch are out of scope.

## Resource and publication boundaries

- Zero-cost policy; no paid API, billing activation, GPU, or external AI.
- No automatic release publication or deployment.
- Workflow artifacts are temporary GitHub Actions artifacts with seven-day retention, not KIT archival.
- No secrets or private datasets are read or exported.

## Status discipline

A passing build proves packaging and integrity checks, not scientific correctness or production readiness. Report DONE, PARTIAL, BLOCKED, and NOT TESTED accurately.
