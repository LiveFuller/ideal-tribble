import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class EnvironmentAlignmentTest(unittest.TestCase):
    def test_devcontainer_python_matches_ci_python(self) -> None:
        devcontainer = json.loads((ROOT / ".devcontainer" / "devcontainer.json").read_text(encoding="utf-8"))
        workflow = (ROOT / ".github" / "workflows" / "verify.yml").read_text(encoding="utf-8")

        image_match = re.fullmatch(r"mcr\.microsoft\.com/devcontainers/python:(\d+\.\d+)", devcontainer["image"])
        workflow_match = re.search(r"python-version:\s*['\"]?(\d+\.\d+)['\"]?", workflow)

        self.assertIsNotNone(image_match)
        self.assertIsNotNone(workflow_match)
        self.assertEqual(image_match.group(1), workflow_match.group(1))

    def test_vscode_terminal_paths_cover_all_desktop_platforms(self) -> None:
        settings = json.loads((ROOT / ".vscode" / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(
            settings["terminal.integrated.env.windows"]["PATH"],
            "${workspaceFolder}\\.venv\\Scripts;${env:PATH}",
        )
        for platform in ["linux", "osx"]:
            with self.subTest(platform=platform):
                self.assertEqual(
                    settings[f"terminal.integrated.env.{platform}"]["PATH"],
                    "${workspaceFolder}/.venv/bin:${env:PATH}",
                )


if __name__ == "__main__":
    unittest.main()
