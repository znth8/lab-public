#!/usr/bin/env python3
"""Offline, dependency-free structural and policy validator for LAB Public Edition."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

# Make sibling repository packages importable when this file is run as a script.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
VALID_PROJECT_STATES = {
    "idea", "research", "experiment", "prototype",
    "internal_review", "graduated", "archived",
}
VALID_EXPERIMENT_STATES = {"draft", "running", "completed", "stopped"}
VALID_DATA_CLASSES = {"public", "synthetic", "internal_redacted"}
ID_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _is_nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_string_list(value: Any) -> bool:
    return isinstance(value, list) and all(_is_nonempty(item) for item in value)


def _valid_date(value: Any) -> bool:
    if not isinstance(value, str) or not DATE_PATTERN.fullmatch(value):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


PROJECT_FIELDS = {
    "schema_version", "id", "name", "status", "owner", "purpose", "created_on",
    "updated_on", "scope", "data_classification", "external_ai", "cost_policy",
    "dependencies", "acceptance_criteria",
}
EXPERIMENT_FIELDS = {
    "schema_version", "id", "project_id", "title", "status", "owner", "question",
    "hypothesis", "method", "environment", "data_classification", "external_ai",
    "cost_policy", "success_criteria", "outcome", "decision", "created_on", "updated_on",
}


def _reject_unknown_fields(record: dict[str, Any], allowed: set[str], label: str) -> list[str]:
    unknown = sorted(set(record) - allowed)
    return [f"{label}: unsupported field(s): {', '.join(unknown)}."] if unknown else []


def _validate_common(record: dict[str, Any], label: str) -> list[str]:
    errors: list[str] = []
    if record.get("schema_version") != "1.0":
        errors.append(f"{label}: schema_version must be '1.0'.")
    value = record.get("id")
    if not isinstance(value, str) or not ID_PATTERN.fullmatch(value):
        errors.append(f"{label}: id must use lowercase kebab-case.")
    for field in ("created_on", "updated_on"):
        if not _valid_date(record.get(field)):
            errors.append(f"{label}: {field} must be a valid ISO date (YYYY-MM-DD).")
    return errors


def _validate_cost_policy(record: dict[str, Any], label: str) -> list[str]:
    policy = record.get("cost_policy")
    if not isinstance(policy, dict):
        return [f"{label}: cost_policy object is required."]
    errors: list[str] = []
    for field in ("maximum_idr", "maximum_usd"):
        value = policy.get(field)
        if type(value) not in (int, float) or value != 0:
            errors.append(f"{label}: {field} must remain exactly 0.")
    if policy.get("paid_services_allowed") is not False:
        errors.append(f"{label}: paid_services_allowed must be false.")
    return errors


def _validate_data_and_external_ai(record: dict[str, Any], label: str) -> list[str]:
    errors: list[str] = []
    classes = record.get("data_classification")
    if not isinstance(classes, list) or not classes:
        errors.append(f"{label}: data_classification must be a non-empty list.")
        classes = []
    elif any(not isinstance(item, str) or item not in VALID_DATA_CLASSES for item in classes):
        errors.append(f"{label}: data classification contains a disallowed or unknown class.")
    elif len(set(classes)) != len(classes):
        errors.append(f"{label}: data_classification must not contain duplicates.")

    external = record.get("external_ai")
    if not isinstance(external, dict):
        return errors + [f"{label}: external_ai object is required."]
    if not isinstance(external.get("enabled"), bool):
        errors.append(f"{label}: external_ai.enabled must be boolean.")
    if not isinstance(external.get("provider"), str):
        errors.append(f"{label}: external_ai.provider must be a string.")
    if not isinstance(external.get("data_approved"), bool):
        errors.append(f"{label}: external_ai.data_approved must be boolean.")

    if external.get("enabled") is True:
        if external.get("data_approved") is not True:
            errors.append(f"{label}: external AI requires explicit data_approved=true.")
        if not _is_nonempty(external.get("provider")):
            errors.append(f"{label}: external AI requires a named provider.")
        if not classes or any(
            not isinstance(item, str) or item not in {"public", "synthetic"}
            for item in classes
        ):
            errors.append(f"{label}: external AI is limited to public or synthetic data.")
    return errors


def validate_project(record: Any, source: str = "<project>") -> list[str]:
    if not isinstance(record, dict):
        return [f"{source}: project record must be a JSON object."]
    errors = _validate_common(record, source)
    errors.extend(_reject_unknown_fields(record, PROJECT_FIELDS, source))
    for field in ("name", "owner", "purpose"):
        if not _is_nonempty(record.get(field)):
            errors.append(f"{source}: {field} must be a non-empty string.")

    status = record.get("status")
    if not isinstance(status, str) or status not in VALID_PROJECT_STATES:
        errors.append(f"{source}: status is not a supported project lifecycle state.")

    scope = record.get("scope")
    if not isinstance(scope, dict):
        errors.append(f"{source}: scope object is required.")
    else:
        for field in ("in_scope", "out_of_scope"):
            if not _is_string_list(scope.get(field)):
                errors.append(f"{source}: scope.{field} must be a list of non-empty strings.")

    errors.extend(_validate_data_and_external_ai(record, source))
    errors.extend(_validate_cost_policy(record, source))

    dependencies = record.get("dependencies")
    if not isinstance(dependencies, list) or any(not _is_nonempty(item) for item in dependencies):
        errors.append(f"{source}: dependencies must be a list of non-empty strings.")

    criteria = record.get("acceptance_criteria")
    if not _is_string_list(criteria) or not criteria:
        errors.append(f"{source}: acceptance_criteria must contain at least one non-empty item.")
    return errors


def validate_experiment(
    record: Any,
    known_project_ids: set[str],
    source: str = "<experiment>",
) -> list[str]:
    if not isinstance(record, dict):
        return [f"{source}: experiment record must be a JSON object."]
    errors = _validate_common(record, source)
    errors.extend(_reject_unknown_fields(record, EXPERIMENT_FIELDS, source))
    for field in ("title", "owner", "question", "hypothesis", "method", "environment"):
        if not _is_nonempty(record.get(field)):
            errors.append(f"{source}: {field} must be a non-empty string.")

    project_id = record.get("project_id")
    if not isinstance(project_id, str) or project_id not in known_project_ids:
        errors.append(f"{source}: project_id does not reference a validated project.")

    status = record.get("status")
    if not isinstance(status, str) or status not in VALID_EXPERIMENT_STATES:
        errors.append(f"{source}: status is not a supported experiment state.")
    decision = record.get("decision")
    if not isinstance(decision, str) or decision not in {"pending", "accept", "revise", "reject"}:
        errors.append(f"{source}: decision must be pending, accept, revise or reject.")

    criteria = record.get("success_criteria")
    if not _is_string_list(criteria) or not criteria:
        errors.append(f"{source}: success_criteria must contain at least one non-empty item.")

    errors.extend(_validate_data_and_external_ai(record, source))
    errors.extend(_validate_cost_policy(record, source))
    if not isinstance(record.get("outcome"), str):
        errors.append(f"{source}: outcome must be a string.")
    return errors


def _load_json(path: Path) -> tuple[Any | None, str | None]:
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return None, f"{path}: cannot read valid UTF-8 JSON ({type(exc).__name__})."


def validate_repository(root: Path = ROOT) -> tuple[list[str], int, int]:
    errors: list[str] = []
    project_root = root / "projects"
    experiment_root = root / "experiments"
    if not project_root.is_dir():
        errors.append("projects/: required directory is missing.")
    if not experiment_root.is_dir():
        errors.append("experiments/: required directory is missing.")

    # Validate the schemas and sample records on every offline run. This keeps
    # the documented contract and starter templates from silently drifting.
    for schema_name in ("project.schema.json", "experiment.schema.json"):
        schema_path = root / "schemas" / schema_name
        schema_doc, schema_error = _load_json(schema_path)
        if schema_error:
            errors.append(schema_error)
        elif (
            not isinstance(schema_doc, dict)
            or schema_doc.get("$schema") != "https://json-schema.org/draft/2020-12/schema"
            or schema_doc.get("type") != "object"
            or not isinstance(schema_doc.get("properties"), dict)
            or not isinstance(schema_doc.get("required"), list)
        ):
            errors.append(f"{schema_path.relative_to(root)}: invalid JSON Schema foundation.")

    project_template_path = root / "templates" / "project.json"
    experiment_template_path = root / "templates" / "experiment.json"
    project_template, project_template_error = _load_json(project_template_path)
    experiment_template, experiment_template_error = _load_json(experiment_template_path)
    if project_template_error:
        errors.append(project_template_error)
    else:
        errors.extend(validate_project(project_template, str(project_template_path.relative_to(root))))
    if experiment_template_error:
        errors.append(experiment_template_error)
    elif isinstance(project_template, dict) and isinstance(project_template.get("id"), str):
        errors.extend(
            validate_experiment(
                experiment_template,
                {project_template["id"]},
                str(experiment_template_path.relative_to(root)),
            )
        )
    else:
        errors.append("templates/experiment.json: cannot validate without a valid project template ID.")

    project_files = sorted(project_root.glob("*/project.json")) if project_root.is_dir() else []
    experiment_files = sorted(experiment_root.rglob("*.json")) if experiment_root.is_dir() else []
    known_projects: set[str] = set()

    for path in project_files:
        record, load_error = _load_json(path)
        if load_error:
            errors.append(load_error)
            continue
        project_errors = validate_project(record, str(path.relative_to(root)))
        errors.extend(project_errors)
        if not (path.parent / "README.md").is_file():
            errors.append(f"{path.parent.relative_to(root)}: README.md is required for each project.")
        if isinstance(record, dict) and not project_errors:
            project_id = record["id"]
            if path.parent.name != project_id:
                errors.append(
                    f"{path.relative_to(root)}: directory name must match project id '{project_id}'."
                )
            elif project_id in known_projects:
                errors.append(f"{path.relative_to(root)}: duplicate project id '{project_id}'.")
            else:
                known_projects.add(project_id)

    for path in experiment_files:
        record, load_error = _load_json(path)
        if load_error:
            errors.append(load_error)
            continue
        errors.extend(validate_experiment(record, known_projects, str(path.relative_to(root))))
        if isinstance(record, dict):
            experiment_id = record.get("id")
            project_id = record.get("project_id")
            if isinstance(experiment_id, str) and path.stem != experiment_id:
                errors.append(
                    f"{path.relative_to(root)}: filename must match experiment id '{experiment_id}'."
                )
            if isinstance(project_id, str) and path.parent.name != project_id:
                errors.append(
                    f"{path.relative_to(root)}: directory must match project_id '{project_id}'."
                )

    # Validate the self-contained LAB research contract without network access.
    research_schema_path = root / "schemas" / "research-brief.schema.json"
    research_brief_path = root / "templates" / "research_brief.json"
    research_schema, schema_error = _load_json(research_schema_path)
    if schema_error:
        errors.append(schema_error)
    elif (
        not isinstance(research_schema, dict)
        or research_schema.get("$schema") != "https://json-schema.org/draft/2020-12/schema"
        or research_schema.get("type") != "object"
        or not isinstance(research_schema.get("properties"), dict)
        or "research_question" not in research_schema.get("properties", {})
        or "providers" not in research_schema.get("properties", {})
    ):
        errors.append("schemas/research-brief.schema.json: invalid LAB research brief contract.")

    research_brief, brief_error = _load_json(research_brief_path)
    if brief_error:
        errors.append(brief_error)
    else:
        try:
            from lab_research.engine import validate_brief
            errors.extend(
                f"templates/research_brief.json: {item}"
                for item in validate_brief(research_brief)
            )
        except ImportError:
            errors.append("lab_research.engine: research validator cannot be imported.")

    return errors, len(project_files), len(experiment_files)


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate LAB project and experiment records offline.")
    parser.add_argument(
        "--root",
        type=Path,
        default=ROOT,
        help="LAB repository root (default: detected repository root).",
    )
    args = parser.parse_args()

    errors, project_count, experiment_count = validate_repository(args.root.resolve())
    if errors:
        print("LAB validation: FAIL")
        for error in errors:
            print(f"- {error}")
        print(f"Checked {project_count} project record(s) and {experiment_count} experiment record(s).")
        return 1

    print("LAB validation: PASS")
    print(f"Checked {project_count} project record(s) and {experiment_count} experiment record(s).")
    print("No paid-cost declarations, unsupported data classes or broken experiment references were found.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
