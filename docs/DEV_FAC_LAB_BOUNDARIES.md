# Research lane boundaries and candidate handoff

This public document clarifies responsibilities among independent public projects without creating cross-repository execution.

## LAB-PUBLIC mandate
LAB-PUBLIC researches public technologies, gathers bounded public-source evidence, runs its own reproducible experiments, and packages research reports and experiment evidence. Its existing research engine and repository-local runner remain authoritative.

## DEV and FAC are separate work domains
- DEV evaluates technologies and produces reviewable engine-development candidates.
- FAC defines artifact-production recipes, manifests, quality evidence, and candidate packages.
- LAB-PUBLIC does not become a general build service, shared compute pool, or task dispatcher for DEV/FAC.
- DEV and FAC do not dispatch their source-code work to LAB-PUBLIC.

## Compute and execution
Each repository runs only its own authorized workflows in its own repository context or explicitly authorized local environment. GitHub-hosted runners are repository workflow compute, not a transferable shared GPU/CPU service. No remote task intake, cross-repository checkout, or shared worker fleet is enabled here.

## Evidence and reuse
Research reports must retain source references, timestamps, query limits, and known limitations. A research result is not proof of license rights. Before integrating any code, model, dataset, or media asset, the consuming project must independently review the exact version, license, provenance, security posture, and compatibility.

## Handoff status
A report or package is a candidate output only. Any downstream consumer must independently verify source identity, commit, manifest, digests, rights, and tests. Artifact retrieval must never trigger a new research or build task.
