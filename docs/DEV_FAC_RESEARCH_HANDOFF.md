# Public DEV / FAC Research Handoff Contract

This document defines the public handoff boundary among LAB-PUBLIC, LABRUN, DEV, and FAC. It does not define or expose private infrastructure, internal repositories, credentials, storage destinations, or live integrations.

## Public repository responsibilities

| Repository | Owns | Must not claim |
|---|---|---|
| LAB-PUBLIC | Public-source discovery, bounded research, evidence maps, reproducible research runs | Engine code changes, private source access, shared compute |
| LABRUN | Its own bounded public/synthetic experiments and research packaging | General cross-repository worker service |
| DEV | Public technology evaluation, engine prototypes, compatibility/security/performance review evidence, candidate changes | Automatic consumer writes, merge, production deployment |
| FAC | Public artifact-production recipes, manifests, quality evidence, and candidate packages | Guaranteed GPU availability, generation success, external acceptance, external upload |
| External consumer | Independent validation, rights review, integration decisions, and destination-owned storage | Automatic acceptance based on a research report or manifest alone |

## Handoff from LAB-PUBLIC to DEV

LAB-PUBLIC may produce a research record containing:
- topic and research run identifier;
- source references and retrieval timestamps;
- evidence excerpts or metadata permitted for public redistribution;
- limitations, uncertainty and license-review flags;
- reproducibility metadata and checksums.

A research record is only a candidate input. DEV must independently validate task scope, acceptance criteria, risk, expiry, and license/security implications. A research report never authorizes a code change.

## Handoff from LAB-PUBLIC to FAC

LAB-PUBLIC may research public model, library, dataset and workflow capabilities relevant to artifact production. FAC may consume those findings as optional planning references, after independent license, safety, compatibility and resource review.

Research discovery must not trigger a generation job, GPU allocation, paid service, publication, or storage upload.

## Compute isolation

The public research runner belongs to LAB-PUBLIC and is restricted to LAB-PUBLIC's own bounded public/synthetic tasks. LABRUN and Runner also have repository-local execution boundaries. Neither may be repurposed as a shared worker endpoint by documentation alone.

DEV and FAC maintain separate repository-local task identities, budgets, and audit trails. A future shared physical worker layer requires an explicitly authorized provider adapter, least-privilege credentials, sandboxing, budget ceilings, cancellation, provenance, and failure isolation. No such shared dispatch is enabled by this contract.

## External artifact delivery

FAC can prepare a handoff candidate. Any external consumer must independently verify artifact checksum, provenance, format, license, safety checks as applicable, and acceptance criteria before accepting or storing it. A manifest proves integrity, not correctness, ownership, rights, or successful delivery.

No external archive, storage account, cloud upload, or cross-repository transfer is configured or operational in this public edition. A future transfer requires a separately reviewed interface and independent receipt/read-back verification.

## Status vocabulary

Use only:
- DONE: implementation and required tests verified;
- PARTIAL: some implementation exists, but integration or validation is incomplete;
- BLOCKED: an external prerequisite prevents progress;
- NOT TESTED: no verification evidence exists.

Do not infer production readiness from a passing unit test or a successful public research run.
