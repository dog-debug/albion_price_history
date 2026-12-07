import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


class ValidateJsonRandomTests(unittest.TestCase):
    def test_workflow_uses_sparse_partial_checkout(self):
        workflow_path = REPO_ROOT / ".github" / "workflows" / "validate-json.yml"
        workflow = workflow_path.read_text(encoding="utf-8")

        self.assertIn("uses: actions/checkout@v5", workflow)
        self.assertIn("filter: blob:none", workflow)
        self.assertIn("sparse-checkout:", workflow)
        self.assertIn("--git-sample", workflow)
        self.assertNotIn("python validate_json_random.py . --all --fix", workflow)

    def test_git_sample_mode_validates_without_checkout_blobs(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
            formatted = root / "albion_data_dumps" / "west" / "formatted"
            formatted.mkdir(parents=True)
            (formatted / "A.json").write_text(
                json.dumps([{"timestamp": "2024-01-01T00:00:00Z"}]),
                encoding="utf-8",
            )
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            subprocess.run(["git", "commit", "-qm", "test"], cwd=root, check=True)
            subprocess.run(["git", "rm", "-qr", "--cached", "albion_data_dumps"], cwd=root, check=True)

            result = subprocess.run(
                [sys.executable, str(REPO_ROOT / "validate_json_random.py"), ".", "--git-sample", "1"],
                cwd=root,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0)
            self.assertIn("[SUMMARY] Valid: 1/1; Invalid: 0; Mode: sampled", result.stdout)

    def test_directory_mode_reports_invalid_file(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            formatted = root / "albion_data_dumps" / "west" / "formatted"
            formatted.mkdir(parents=True)

            valid_payload = [{
                "timestamp": "2024-01-01T00:00:00Z",
                "city": "bridgewatch",
                "quality": 1,
                "server": "west",
                "sellPrice": 10,
                "buyPrice": 10,
                "quantity": 1,
            }]
            (formatted / "A.json").write_text(json.dumps(valid_payload), encoding="utf-8")
            (formatted / "B.json").write_text('{bad json}', encoding="utf-8")

            result = subprocess.run(
                [sys.executable, str(REPO_ROOT / "validate_json_random.py"), str(root), "--all"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 1)
            self.assertIn("[SUMMARY] Valid: 1/2; Invalid: 1", result.stdout)

    def test_directory_mode_passes_for_valid_files(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            formatted = root / "albion_data_dumps" / "west" / "formatted"
            formatted.mkdir(parents=True)

            payload = [{
                "timestamp": "2024-01-01T00:00:00Z",
                "city": "bridgewatch",
                "quality": 1,
                "server": "west",
                "sellPrice": 10,
                "buyPrice": 10,
                "quantity": 1,
            }]
            (formatted / "A.json").write_text(json.dumps(payload), encoding="utf-8")

            result = subprocess.run(
                [sys.executable, str(REPO_ROOT / "validate_json_random.py"), str(root), "--all"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0)
            self.assertIn("[SUMMARY] Valid: 1/1; Invalid: 0", result.stdout)

    def test_directory_mode_auto_fixes_invalid_json(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            formatted = root / "albion_data_dumps" / "east" / "formatted"
            formatted.mkdir(parents=True)

            invalid = "[{'timestamp':'2024-01-01T00:00:00Z','city':'bridgewatch','quality':1,},{'timestamp':'2024-01-02T00:00:00Z','city':'bridgewatch','quality':2,}]"
            file_path = formatted / "B.json"
            file_path.write_text(invalid, encoding="utf-8")

            result = subprocess.run(
                [sys.executable, str(REPO_ROOT / "validate_json_random.py"), str(root), "--all", "--fix"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0)
            self.assertIn("[SUMMARY] Valid: 1/1; Invalid: 0", result.stdout)
            loaded = json.loads(file_path.read_text(encoding="utf-8"))
            self.assertEqual(len(loaded), 2)


if __name__ == "__main__":
    unittest.main()
