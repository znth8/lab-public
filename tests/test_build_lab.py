import unittest

from tools.build_lab import included_files, ROOT


class PublicResearchPackageTests(unittest.TestCase):
    def test_specialist_research_identity_files_are_in_public_package(self):
        paths = {path.relative_to(ROOT).as_posix() for path in included_files()}
        self.assertIn("RESEARCH_CHARTER.md", paths)
        self.assertIn("RESEARCH_SPECIALIZATION.md", paths)
        self.assertIn(".research/research-profile.json", paths)

    def test_no_secret_directory_or_private_audit_adapter_is_in_package(self):
        paths = {path.relative_to(ROOT).as_posix() for path in included_files()}
        self.assertFalse(any(".secrets" in path.split("/") for path in paths))
        self.assertNotIn("lab_research/github_repo_audit.py", paths)


if __name__ == "__main__":
    unittest.main()
