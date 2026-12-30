# LAB Public Edition — Publication Manifest

- Public version: `0.1.0-preview`
- Publication date: `2026-12-29`
- Destination repository: `znth8/lab-public`
- Source snapshot: `nznth/lab`, branch `main`
- Source commit: `241cd6e7f88e5c4bb471102f9b544ea76ac138f7`
- Distribution model: curated copy with a fresh public-repository history

## Included source files

- `RESEARCH_CHARTER.md` and `RESEARCH_SPECIALIZATION.md`\n- `.research/research-profile.json` (public research-domain capability profile)\n- `lab_research/__init__.py`
- `lab_research/engine.py` (public-edition User-Agent and source URL)
- `lab_research/autopilot.py`
- `lab_research/audit_run.py`
- `tools/validate_lab.py` (public-edition description)
- Offline test suite, excluding private-repository audit tests
- Project, experiment, and research-brief schemas and starter templates
- Public-source connector documentation and public project lifecycle guides

## Deliberately excluded

- `lab_research/github_repo_audit.py` and its tests
- APEX/SYNC private-repository audit documentation
- Historical integration workflow snapshots
- Private LAB governance, owner-approval, and internal operating records
- Gemini assistant workflows and external-provider integration snapshots
- Colab notebooks and unreviewed external-runtime assets
- Local research outputs and private project data
- All source repository branches, tags, and Git history

## Transformations

- Replaced the research engine User-Agent repository URL with the public-edition URL.
- Updated schema identifiers to the public repository.
- Rebranded the validator docstring for the public edition.
- Created new public README, privacy, lifecycle, security, contribution, and publication documents.
- No private source history was copied.

## Review note

This manifest describes the selected publication set, not an independent legal opinion or a guarantee that every upstream third-party metadata field or excerpt is redistributable. Provider terms and source licenses still apply.
