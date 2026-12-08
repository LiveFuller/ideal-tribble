import shutil
import tempfile
import unittest
from pathlib import Path

import yaml

import setup
from setup import (
    clickhouse_sql_identifier,
    parse_profile_credentials,
    render_profile,
    run_dbt_debug,
    venv_tool_paths,
)


class ClickHouseSqlIdentifierTest(unittest.TestCase):
    def test_quotes_identifier(self) -> None:
        self.assertEqual(clickhouse_sql_identifier("student_yt_raw"), "`student_yt_raw`")

    def test_escapes_backticks(self) -> None:
        self.assertEqual(clickhouse_sql_identifier("a`b"), "`a``b`")


class ProfileCredentialsTest(unittest.TestCase):
    def test_rendered_passwords_roundtrip(self) -> None:
        for password in ["plain", 'quote"inside', r"back\slash", 'both\\"', "line\nbreak"]:
            with self.subTest(password=password):
                content = render_profile("student", password, "student_yt_staging")
                loaded = yaml.safe_load(content)
                self.assertEqual(
                    loaded["dbs_project"]["outputs"]["dev"]["password"],
                    password,
                )
                self.assertEqual(parse_profile_credentials(content), ("student", password))

    def test_legacy_plain_password_roundtrip(self) -> None:
        content = """dbs_project:
  outputs:
    dev:
      user: student
      password: plain123
"""
        self.assertEqual(parse_profile_credentials(content), ("student", "plain123"))

    def test_legacy_plain_password_with_spaces_roundtrip(self) -> None:
        content = """dbs_project:
  outputs:
    dev:
      user: student
      password: my legacy pass  # trailing comment
"""
        loaded_password = yaml.safe_load(content)["dbs_project"]["outputs"]["dev"]["password"]
        self.assertEqual(loaded_password, "my legacy pass")
        self.assertEqual(parse_profile_credentials(content), ("student", "my legacy pass"))

    def test_special_user_and_schema_roundtrip(self) -> None:
        user = 'user"name with spaces'
        schema = "schema:with#special chars"
        content = render_profile(user, "password", schema)
        loaded = yaml.safe_load(content)["dbs_project"]["outputs"]["dev"]
        self.assertEqual(loaded["user"], user)
        self.assertEqual(loaded["schema"], schema)
        self.assertEqual(parse_profile_credentials(content), (user, "password"))


class ProjectRenameTest(unittest.TestCase):
    def test_set_project_name_rewrites_project_var_and_model_key(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copy(Path(__file__).resolve().parents[1] / "dbt_project.yml", root / "dbt_project.yml")
            original_root = setup.PROJECT_ROOT
            setup.PROJECT_ROOT = root
            try:
                setup.set_project_name("gt")
                setup.set_project_name("capstone")
                data = yaml.safe_load((root / "dbt_project.yml").read_text(encoding="utf-8"))
            finally:
                setup.PROJECT_ROOT = original_root

        self.assertEqual(data["name"], "capstone")
        self.assertEqual(data["vars"]["project_name"], "capstone")
        self.assertEqual(list(data["models"]), ["capstone"])


class VenvToolPathsTest(unittest.TestCase):
    def test_windows_paths(self) -> None:
        python_path, dbt_path = venv_tool_paths(Path(".venv"), True)
        self.assertEqual(python_path, Path(".venv/Scripts/python.exe"))
        self.assertEqual(dbt_path, Path(".venv/Scripts/dbt.exe"))

    def test_posix_paths(self) -> None:
        python_path, dbt_path = venv_tool_paths(Path(".venv"), False)
        self.assertEqual(python_path, Path(".venv/bin/python"))
        self.assertEqual(dbt_path, Path(".venv/bin/dbt"))


class RunDbtDebugTest(unittest.TestCase):
    def make_fake_dbt(self, directory: Path, exit_code: int) -> str:
        executable = directory / "dbt"
        executable.write_text(f"#!/bin/sh\nexit {exit_code}\n", encoding="utf-8")
        executable.chmod(0o755)
        return str(executable)

    def test_dbt_debug_success_does_not_raise(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work_dir = Path(tmp)
            run_dbt_debug(self.make_fake_dbt(work_dir, 0), work_dir)

    def test_dbt_debug_failure_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work_dir = Path(tmp)
            with self.assertRaisesRegex(RuntimeError, "dbt debug failed with exit code 7"):
                run_dbt_debug(self.make_fake_dbt(work_dir, 7), work_dir)


if __name__ == "__main__":
    unittest.main()
