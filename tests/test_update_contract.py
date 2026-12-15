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
            r'-DestinationPath\s+"([^"]+\.zip)"', workflow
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

    def test_updater_rejects_unknown_or_non_ancestor_versions(self):
        app = (ROOT / "assistant" / "main.py").read_text(encoding="utf-8")
        self.assertIn('comparison.get("status") == "ahead"', app)
        self.assertIn('comparison.get("status") == "behind"', app)
        self.assertIn("re.fullmatch(r\"[0-9a-fA-F]{40}\"", app)
        self.assertIn("Автообновление заблокировано", app)

    def test_installer_validates_archive_and_installed_version_before_copy(self):
        updater = (ROOT / "update.ps1").read_text(encoding="utf-8")
        self.assertIn("[string]$ExpectedVersion", updater)
        self.assertIn("[string]$LocalVersion", updater)
        self.assertIn("$packageVersion -ine $ExpectedVersion", updater)
        self.assertIn("$installedVersion -ine $LocalVersion", updater)
        self.assertLess(updater.index("$packageVersion -ine $ExpectedVersion"), updater.index("robocopy $source $TargetDir"))

    def test_stale_main_build_cannot_overwrite_rolling_release(self):
        workflow = (ROOT / ".github" / "workflows" / "build-windows.yml").read_text(encoding="utf-8")
        self.assertIn("git ls-remote origin refs/heads/main", workflow)
        self.assertIn("steps.release_guard.outputs.publish == 'true'", workflow)
        self.assertIn("cancel-in-progress: true", workflow)
        self.assertIn("github.event.pull_request.number || github.ref", workflow)

    def test_setup_does_not_train_model_as_an_installation_side_effect(self):
        setup = (ROOT / "setup.ps1").read_text(encoding="utf-8")
        self.assertNotRegex(setup, r'(?im)^\s*&\s*\$VenvPython\s+.*train_brain\.py')


if __name__ == "__main__":
    unittest.main()
