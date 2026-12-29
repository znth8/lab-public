"""Bounded local task runner for LAB-owned public research only.

This runner never checks out other repositories, executes arbitrary commands,
loads plugins, enables external AI, or accepts private inputs.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .autopilot import AutopilotConfig, run_autonomous_research
from .engine import ResearchError

ALLOWED_FIELDS = {
    "task_type", "topic", "question", "data_classification", "external_ai",
    "maximum_cost_idr", "allow_network", "confirm_public_data",
    "max_rounds", "queries_per_round", "max_documents",
}


def validate_task(task: Any) -> list[str]:
    if not isinstance(task, dict):
        return ["task envelope must be a JSON object"]
    errors = []
    unknown = sorted(set(task) - ALLOWED_FIELDS)
    if unknown:
        errors.append("unsupported task fields: " + ", ".join(unknown))
    if task.get("task_type") != "research":
        errors.append("only task_type='research' is supported")
    if not isinstance(task.get("topic"), str) or not task["topic"].strip() or len(task["topic"]) > 180:
        errors.append("topic must contain 1 to 180 characters")
    if task.get("data_classification") not in (["public"], ["synthetic"]):
        errors.append("data_classification must be exactly ['public'] or ['synthetic']")
    if task.get("external_ai") is not False:
        errors.append("external_ai must be false")
    if type(task.get("maximum_cost_idr")) not in (int, float) or task["maximum_cost_idr"] != 0:
        errors.append("maximum_cost_idr must be exactly 0")
    if type(task.get("allow_network")) is not bool or type(task.get("confirm_public_data")) is not bool:
        errors.append("network consent fields must be explicit booleans")
    for field, low, high in (("max_rounds", 1, 3), ("queries_per_round", 1, 2), ("max_documents", 1, 60)):
        value = task.get(field, {"max_rounds": 3, "queries_per_round": 2, "max_documents": 60}[field])
        if type(value) is not int or not low <= value <= high:
            errors.append(f"{field} must be an integer from {low} to {high}")
    question = task.get("question")
    if question is not None and (not isinstance(question, str) or len(question) > 1000):
        errors.append("question must be a string of at most 1000 characters")
    return errors


def run_task(task: dict[str, Any], output_root: Path = Path("research/runs")) -> dict[str, Any]:
    errors = validate_task(task)
    if errors:
        raise ValueError("; ".join(errors))
    output_root = output_root.resolve()
    allowed_root = (Path.cwd() / "research" / "runs").resolve()
    if output_root != allowed_root:
        raise ValueError("output directory is restricted to research/runs")
    result = run_autonomous_research(
        task["topic"], output_root, research_question=task.get("question"),
        config=AutopilotConfig(
            max_rounds=task.get("max_rounds", 3),
            queries_per_round=task.get("queries_per_round", 2),
            max_documents=task.get("max_documents", 60),
        ),
        allow_network=task["allow_network"],
        confirm_public_data=task["confirm_public_data"],
    )
    return {"status": result["workflow"]["status"],
            "session_dir": result["session_dir"],
            "total_unique_sources": result["workflow"]["total_unique_sources"],
            "provider_request_upper_bound": result["workflow"]["provider_request_upper_bound"]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run one bounded LAB-owned public research task.")
    parser.add_argument("--task", required=True, type=Path, help="Path to a JSON task envelope.")
    args = parser.parse_args(argv)
    try:
        task = json.loads(args.task.read_text(encoding="utf-8"))
        result = run_task(task)
    except (OSError, json.JSONDecodeError, ValueError, ResearchError) as exc:
        print(f"LAB runner stopped safely: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
