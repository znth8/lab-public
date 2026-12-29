import json
import unittest
from pathlib import Path

from lab_research.engine import validate_brief

ROOT = Path(__file__).resolve().parents[1]


class ResearchSchemaTests(unittest.TestCase):
    def test_brief_schema_is_json_schema_2020_12(self):
        schema = json.loads((ROOT / "schemas" / "research-brief.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(schema["type"], "object")
        self.assertIn("research_question", schema["required"])
        self.assertIn("providers", schema["required"])

    def test_example_brief_matches_runtime_contract(self):
        brief = json.loads((ROOT / "templates" / "research_brief.json").read_text(encoding="utf-8"))
        self.assertEqual(validate_brief(brief), [])

    def test_research_runs_are_ignored(self):
        ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("/research/runs/", ignore)


if __name__ == "__main__":
    unittest.main()
