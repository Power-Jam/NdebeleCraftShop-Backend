import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app.database.Database import Database
from app.repository.UserRepository import UserRepository
from app.security.passwords import verify_password
from scripts.create_admin import main


class AdminSetupTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = TemporaryDirectory()
        self.database_path = Path(self.directory.name) / "database.db"

    def tearDown(self) -> None:
        self.directory.cleanup()

    @property
    def repository(self) -> UserRepository:
        return UserRepository(Database(self.database_path))

    def run_setup(
        self,
        password: str = "Setup-test-password-123!",
        confirmation: str = "Setup-test-password-123!",
        *,
        replace: bool = False,
    ) -> tuple[int, str]:
        arguments = ["create_admin"] + (["--replace"] if replace else [])
        output = io.StringIO()
        with (
            patch.object(sys, "argv", arguments),
            patch("builtins.input", side_effect=["Admin", "admin@example.com"]),
            patch("scripts.create_admin.getpass", side_effect=[password, confirmation]),
            patch("scripts.create_admin.Database", side_effect=lambda: Database(self.database_path)),
            redirect_stdout(output),
        ):
            result = main()
        return result, output.getvalue()

    def test_setup_creates_a_hashed_admin_without_printing_credentials(self) -> None:
        result, output = self.run_setup()
        self.assertEqual(result, 0)
        user = self.repository.get_user_by_email("admin@example.com")
        self.assertIsNotNone(user)
        if user is not None:
            self.assertTrue(verify_password("Setup-test-password-123!", user.password_hash))
            self.assertNotIn(user.password_hash, output)
        self.assertNotIn("Setup-test-password-123!", output)

    def test_mismatched_confirmation_does_not_create_a_database(self) -> None:
        result, _ = self.run_setup(confirmation="different")
        self.assertEqual(result, 1)
        self.assertFalse(self.database_path.exists())

    def test_replacing_credentials_requires_the_explicit_flag(self) -> None:
        result, _ = self.run_setup()
        self.assertEqual(result, 0)
        replacement = "Replacement-test-password-456!"
        result, _ = self.run_setup(replacement, replacement)
        self.assertEqual(result, 1)
        result, _ = self.run_setup(replacement, replacement, replace=True)
        self.assertEqual(result, 0)
        user = self.repository.get_user_by_email("admin@example.com")
        self.assertIsNotNone(user)
        if user is not None:
            self.assertTrue(verify_password(replacement, user.password_hash))
            self.assertFalse(verify_password("Setup-test-password-123!", user.password_hash))


if __name__ == "__main__":
    unittest.main()
