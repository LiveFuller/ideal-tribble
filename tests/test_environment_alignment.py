import json
import re
import unittest
from pathlib import Path

from setup import VSCODE_EXTENSIONS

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

    def test_vscode_extension_lists_do_not_drift(self) -> None:
        expected = set(VSCODE_EXTENSIONS)
        recommendations = json.loads((ROOT / ".vscode" / "extensions.json").read_text(encoding="utf-8"))["recommendations"]
        devcontainer = json.loads((ROOT / ".devcontainer" / "devcontainer.json").read_text(encoding="utf-8"))
        devcontainer_extensions = devcontainer["customizations"]["vscode"]["extensions"]

        install_script = (ROOT / "install_vscode_extensions.ps1").read_text(encoding="utf-8")
        script_block = re.search(r"\$extensions\s*=\s*@\((.*?)\)", install_script, re.DOTALL)
        self.assertIsNotNone(script_block)
        scripted_extensions = re.findall(r'"([a-z0-9-]+\.[a-z0-9-]+)"', script_block.group(1), re.IGNORECASE)

        self.assertEqual(set(recommendations), expected)
        self.assertEqual(set(devcontainer_extensions), expected)
        self.assertEqual(set(scripted_extensions), expected)


if __name__ == "__main__":
    unittest.main()
