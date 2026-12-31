#!/usr/bin/env python3
"""Create a deterministic, allowlisted source bundle for LAB Public Edition."""
from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
ALLOWLIST = (
    "README.md", "capability.json", "VERSION", "LICENSE_STATUS.md", "SECURITY.md",
    "CONTRIBUTING.md", "CODE_OF_CONDUCT.md", "PUBLICATION_MANIFEST.md",
    "RESEARCH_CHARTER.md", "RESEARCH_SPECIALIZATION.md", ".research/research-profile.json",
    "lab_research", "tools", "schemas", "templates", "examples", "docs",
    "projects/README.md", "experiments/README.md", "research/README.md",
)
EXCLUDED_PARTS = {".git", "__pycache__", "runs", "dist", ".secrets"}
FIXED_TIME = (2020, 1, 1, 0, 0, 0)


def included_files() -> list[Path]:
    found: set[Path] = set()
    for item in ALLOWLIST:
        path = ROOT / item
        if path.is_file():
            found.add(path)
        elif path.is_dir():
            for child in path.rglob("*"):
                if child.is_file() and not (set(child.parts) & EXCLUDED_PARTS):
                    found.add(child)
    return sorted(found, key=lambda p: p.relative_to(ROOT).as_posix())


def main() -> int:
    DIST.mkdir(exist_ok=True)
    archive = DIST / "lab-public-source.zip"
    manifest_path = DIST / "build-manifest.json"
    files = included_files()
    records = []
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for path in files:
            relative = path.relative_to(ROOT).as_posix()
            data = path.read_bytes()
            info = zipfile.ZipInfo(relative, FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, data)
            records.append({"path": relative, "size": len(data),
                            "sha256": hashlib.sha256(data).hexdigest()})
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    manifest = {"format": "lab-public-source-bundle-v1", "file_count": len(records),
                "archive": archive.name, "archive_sha256": digest, "files": records}
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Built {archive.name}: {len(records)} allowlisted files; sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
