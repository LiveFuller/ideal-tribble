import tempfile
import unittest
from pathlib import Path

from setup import run_dbt_debug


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
