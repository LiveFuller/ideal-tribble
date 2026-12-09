import sys
import unittest
from pathlib import Path

from scripts.run_sandbox_pipeline import PASSWORD, redact_secrets, run_process


class SandboxSecurityTest(unittest.TestCase):
    def test_redact_secrets_hides_ephemeral_password(self) -> None:
        self.assertEqual(redact_secrets(f"token {PASSWORD} end"), "token <redacted> end")

    def test_failed_process_error_redacts_password(self) -> None:
        command = [sys.executable, "-c", f"print('{PASSWORD}'); raise SystemExit(3)"]
        with self.assertRaises(RuntimeError) as ctx:
            run_process(command, cwd=Path.cwd())
        message = str(ctx.exception)
        self.assertNotIn(PASSWORD, message)
        self.assertIn("<redacted>", message)


if __name__ == "__main__":
    unittest.main()
