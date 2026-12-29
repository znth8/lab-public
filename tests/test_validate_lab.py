import copy
import unittest

from tools.validate_lab import validate_experiment, validate_project


VALID_PROJECT = {
    "schema_version": "1.0",
    "id": "sample-project",
    "name": "Sample project",
    "status": "idea",
    "owner": "Owner",
    "purpose": "Test project validator",
    "created_on": "2026-12-22",
    "updated_on": "2026-12-22",
    "scope": {"in_scope": ["A small prototype"], "out_of_scope": ["Production"]},
    "data_classification": ["synthetic"],
    "external_ai": {"enabled": False, "provider": "", "data_approved": False},
    "cost_policy": {"maximum_idr": 0, "maximum_usd": 0, "paid_services_allowed": False},
    "dependencies": [],
    "acceptance_criteria": ["A repeatable result is recorded."]
}

VALID_EXPERIMENT = {
    "schema_version": "1.0",
    "id": "sample-experiment",
    "project_id": "sample-project",
    "title": "Sample experiment",
    "status": "draft",
    "owner": "Owner",
    "question": "Can the prototype do X?",
    "hypothesis": "A bounded test can answer X.",
    "method": "Run the defined local test.",
    "environment": "Python 3.11, local/offline",
    "data_classification": ["synthetic"],
    "external_ai": {"enabled": False, "provider": "", "data_approved": False},
    "cost_policy": {"maximum_idr": 0, "maximum_usd": 0, "paid_services_allowed": False},
    "success_criteria": ["The expected result is observed."],
    "outcome": "",
    "decision": "pending",
    "created_on": "2026-12-22",
    "updated_on": "2026-12-22"
}


class ProjectValidationTests(unittest.TestCase):
    def test_valid_project_passes(self):
        self.assertEqual(validate_project(VALID_PROJECT), [])

    def test_nonzero_budget_is_blocked(self):
        record = copy.deepcopy(VALID_PROJECT)
        record["cost_policy"]["maximum_idr"] = 1000
        self.assertTrue(any("maximum_idr" in error for error in validate_project(record)))

    def test_boolean_budget_is_not_accepted_as_zero(self):
        record = copy.deepcopy(VALID_PROJECT)
        record["cost_policy"]["maximum_idr"] = False
        self.assertTrue(any("maximum_idr" in error for error in validate_project(record)))

    def test_paid_service_is_blocked(self):
        record = copy.deepcopy(VALID_PROJECT)
        record["cost_policy"]["paid_services_allowed"] = True
        self.assertTrue(any("paid_services_allowed" in error for error in validate_project(record)))

    def test_sensitive_data_class_is_blocked(self):
        record = copy.deepcopy(VALID_PROJECT)
        record["data_classification"] = ["confidential"]
        self.assertTrue(any("data classification" in error for error in validate_project(record)))

    def test_malformed_data_class_is_rejected_without_crashing(self):
        record = copy.deepcopy(VALID_PROJECT)
        record["data_classification"] = [{"unexpected": "object"}]
        self.assertTrue(any("data classification" in error for error in validate_project(record)))

    def test_unknown_project_fields_are_blocked(self):
        record = copy.deepcopy(VALID_PROJECT)
        record["production_deploy"] = True
        self.assertTrue(any("unsupported field" in error for error in validate_project(record)))

    def test_invalid_lifecycle_state_is_blocked(self):
        record = copy.deepcopy(VALID_PROJECT)
        record["status"] = "production"
        self.assertTrue(any("lifecycle state" in error for error in validate_project(record)))

    def test_external_ai_requires_approval_and_safe_data(self):
        record = copy.deepcopy(VALID_PROJECT)
        record["external_ai"] = {"enabled": True, "provider": "provider-name", "data_approved": False}
        errors = validate_project(record)
        self.assertTrue(any("data_approved" in error for error in errors))

    def test_external_ai_blocks_internal_redacted_data(self):
        record = copy.deepcopy(VALID_PROJECT)
        record["data_classification"] = ["internal_redacted"]
        record["external_ai"] = {"enabled": True, "provider": "provider-name", "data_approved": True}
        self.assertTrue(any("public or synthetic" in error for error in validate_project(record)))

    def test_repository_research_brief_contract_is_validated(self):
        from pathlib import Path
        from tools.validate_lab import validate_repository

        root = Path(__file__).resolve().parents[1]
        errors, _, _ = validate_repository(root)
        self.assertFalse(any("research-brief" in error or "research_brief" in error for error in errors), errors)


class ExperimentValidationTests(unittest.TestCase):
    def test_valid_experiment_passes(self):
        self.assertEqual(validate_experiment(VALID_EXPERIMENT, {"sample-project"}), [])

    def test_unknown_experiment_fields_are_blocked(self):
        record = copy.deepcopy(VALID_EXPERIMENT)
        record["execute_shell"] = "unexpected"
        errors = validate_experiment(record, {"sample-project"})
        self.assertTrue(any("unsupported field" in error for error in errors))

    def test_unknown_project_reference_is_blocked(self):
        errors = validate_experiment(VALID_EXPERIMENT, set())
        self.assertTrue(any("does not reference" in error for error in errors))

    def test_nonzero_experiment_budget_is_blocked(self):
        record = copy.deepcopy(VALID_EXPERIMENT)
        record["cost_policy"]["maximum_usd"] = 0.01
        errors = validate_experiment(record, {"sample-project"})
        self.assertTrue(any("maximum_usd" in error for error in errors))

    def test_experiment_requires_measurable_criteria(self):
        record = copy.deepcopy(VALID_EXPERIMENT)
        record["success_criteria"] = []
        errors = validate_experiment(record, {"sample-project"})
        self.assertTrue(any("success_criteria" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
