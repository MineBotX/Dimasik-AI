"""Regression checks for the Windows portable release/update contract."""
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


class WindowsUpdateContractTests(unittest.TestCase):
    def test_updater_looks_for_the_archive_published_by_ci(self):
        app = (ROOT / "assistant" / "main.py").read_text(encoding="utf-8")
        workflow = (ROOT / ".github" / "workflows" / "build-windows.yml").read_text(encoding="utf-8")
        published = re.search(
            r'DestinationPath\s*=\s*"([^"]+\.zip)"', workflow
        )
        self.assertIsNotNone(published, "CI must declare its portable ZIP output")
        self.assertIn(
            f'a.get("name") == "{Path(published.group(1)).name}"',
            app,
            "The in-app updater must look for the exact CI release asset name",
        )

    def test_updater_finds_executable_at_archive_root_or_nested(self):
        updater = (ROOT / "update.ps1").read_text(encoding="utf-8")
        self.assertIn("Get-ChildItem -LiteralPath $expanded -Filter 'Dimasik.exe' -File -Recurse", updater)

    def test_update_preserves_user_config_and_restarts_application(self):
        updater = (ROOT / "update.ps1").read_text(encoding="utf-8")
        self.assertIn("/XF config.json", updater)
        self.assertIn("Start-Process (Join-Path $TargetDir 'Dimasik.exe')", updater)

    def test_setup_does_not_train_model_as_an_installation_side_effect(self):
        setup = (ROOT / "setup.ps1").read_text(encoding="utf-8")
        self.assertNotRegex(setup, r'(?im)^\s*&\s*\$VenvPython\s+.*train_brain\.py')


if __name__ == "__main__":
    unittest.main()
