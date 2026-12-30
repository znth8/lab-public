# Zenith DEV / FAC Research Handoff Contract

This document defines the boundary between the existing LAB-PUBLIC research system and the planned DEV and FAC public repositories.

## Repository responsibilities

| Repository | Owns | Must not claim |
|---|---|---|
| LAB-PUBLIC | Public-source discovery, bounded research, evidence maps, reproducible research runs | Engine code changes, private repository access, shared compute |
| LABRUN | Its own bounded experiments and research packaging | General cross-repository worker service |
| DEV | Engine-upgrade task intake, compatibility/security/performance review plans, candidate change evidence | Automatic private CORE writes, merge, production deployment |
| FAC | Artifact briefs, production lifecycle metadata, resource ceilings, provenance and handoff manifests | GPU availability, generation success, KIT acceptance, Drive upload |
| CORE | Private engine source, integration authority and policies | Public source of truth |
| KIT | Artifact acceptance, deduplication and its own Drive storage | Unverified external artifact claims |

## Handoff from LAB-PUBLIC to DEV

LAB-PUBLIC may produce a research record containing:
- topic and research run identifier;
- source references and retrieval timestamps;
- evidence excerpts or metadata permitted for public redistribution;
- limitations, uncertainty and license review flags;
- reproducibility metadata and checksums.

A research record is only a candidate input. DEV must independently validate the task envelope, target allowlist, acceptance criteria, risk, expiry, and license/security implications. A research report never authorizes a code change.

## Handoff from LAB-PUBLIC to FAC

LAB-PUBLIC may research public model, library, dataset and workflow capabilities relevant to artifact production. FAC may consume those findings as optional planning references, after independent license, safety, compatibility and resource review.

Research discovery must not trigger a generation job, GPU allocation, paid service, publication, or storage upload.

## Compute isolation

The public research runner currently belongs to LAB-PUBLIC and is restricted to LAB-PUBLIC's own bounded public/synthetic tasks. LABRUN and Runner also have repository-local execution boundaries. Neither may be repurposed as a shared worker endpoint by documentation alone.

DEV and FAC must maintain separate task queues, budgets, task identities and audit trails. A future shared physical worker layer requires an explicitly authorized provider adapter, least-privilege credentials, sandboxing, budget ceilings, cancellation, provenance, and failure isolation. No such shared dispatch is enabled by this contract.

## Artifact handoff

FAC can prepare a handoff candidate. KIT must independently verify artifact checksum, provenance, format, license, malware/safety checks as applicable, and acceptance criteria before accepting or storing it. A manifest proves integrity, not correctness, ownership, rights, or successful delivery.

## Status vocabulary

Use only:
- DONE: implementation and required tests verified;
- PARTIAL: some implementation exists, but integration or validation is incomplete;
- BLOCKED: an external prerequisite prevents progress;
- NOT TESTED: no verification evidence exists.

Do not infer production readiness from a passing unit test or a successful public research run.
