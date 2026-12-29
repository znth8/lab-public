import unittest

from lab_research.runner import validate_task


class RunnerContractTests(unittest.TestCase):
    def valid_task(self):
        return {
            "task_type": "research",
            "topic": "public synthetic systems",
            "data_classification": ["public"],
            "external_ai": False,
            "maximum_cost_idr": 0,
            "allow_network": False,
            "confirm_public_data": False,
        }

    def test_accepts_bounded_public_offline_task(self):
        self.assertEqual(validate_task(self.valid_task()), [])

    def test_rejects_private_data(self):
        task = self.valid_task()
        task["data_classification"] = ["internal"]
        self.assertTrue(any("data_classification" in error for error in validate_task(task)))

    def test_rejects_nonzero_cost(self):
        task = self.valid_task()
        task["maximum_cost_idr"] = 1
        self.assertTrue(any("maximum_cost_idr" in error for error in validate_task(task)))

    def test_rejects_external_ai(self):
        task = self.valid_task()
        task["external_ai"] = True
        self.assertTrue(any("external_ai" in error for error in validate_task(task)))

    def test_rejects_arbitrary_task_type_and_unknown_fields(self):
        task = self.valid_task()
        task["task_type"] = "shell"
        task["command"] = "echo unsafe"
        errors = validate_task(task)
        self.assertTrue(any("task_type" in error for error in errors))
        self.assertTrue(any("unsupported task fields" in error for error in errors))

    def test_rejects_unbounded_limits(self):
        task = self.valid_task()
        task["max_rounds"] = 99
        self.assertTrue(any("max_rounds" in error for error in validate_task(task)))


if __name__ == "__main__":
    unittest.main()
