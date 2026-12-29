# Repository-local engine contract

LAB Public already has its own bounded research engine, autopilot, local runner, deterministic packager and offline integrity audit. This document records its place in the common local-engine pattern; it does not add a second runner.

## Local ownership
- Executes LAB-owned public/synthetic research only.
- Uses the existing strict research task envelope and fixed provider allowlist.
- Network research requires both explicit network consent flags.
- No shell task execution, remote task intake, cross-repository dispatch, shared workers, credentials, or paid services.
- Outputs remain local under ignored research run paths unless explicitly reviewed for publication.

## Common engine shape
Each repository owns its own execution context and adapter. Zenith owns ecosystem orchestration and the private master map; this public repository contains no ecosystem map, private repository inventory, or internal routing data.

## Validation
Run `python tools/validate_lab.py`, `python -m unittest discover -s tests -v`, and `python tools/build_lab.py`.