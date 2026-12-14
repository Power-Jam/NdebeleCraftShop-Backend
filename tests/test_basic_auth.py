import json
import unittest
from base64 import b64encode
from pathlib import Path
from tempfile import TemporaryDirectory

from app.dependencies import get_database
from app.database.Database import Database
from app.main import app
from app.repository.UserRepository import UserRepository
from app.security.passwords import hash_password, verify_password
from tests.api_client import basic_authorization, request
from tests.fixtures import add_test_products

EMAIL = "admin@example.com"
PASSWORD = "Auth-test:password-123!"


class BasicAuthTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.password_hash = hash_password(PASSWORD)

    def setUp(self) -> None:
        self.directory = TemporaryDirectory()
        self.database_path = Path(self.directory.name) / "database.db"
        self.database = Database(self.database_path)
        add_test_products(self.database)
        self.user_repository = UserRepository(self.database)
        self.user_repository.create_admin("Test admin", EMAIL, self.password_hash)
        self.authorization = basic_authorization(EMAIL, PASSWORD)
        app.dependency_overrides[get_database] = self.get_database

    def tearDown(self) -> None:
        del app.dependency_overrides[get_database]
        self.directory.cleanup()

    def get_database(self) -> Database:
        return self.database

    async def test_login_returns_only_public_user_fields(self) -> None:
        status, body, headers = await request("GET", "/api/login", authorization=self.authorization)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"id": 1, "name": "Test admin", "email": EMAIL})
        self.assertNotIn("set-cookie", headers)
        self.assertNotIn(PASSWORD.encode(), body)
        self.assertNotIn(self.password_hash.encode(), body)

    async def test_missing_and_malformed_credentials_return_401(self) -> None:
        for authorization in (
            None, "Bearer token", "Basic !!!", "Basic " + b64encode(b"no-colon").decode(),
        ):
            with self.subTest(authorization=authorization):
                status, _, headers = await request("GET", "/api/login", authorization=authorization)
                self.assertEqual(status, 401)
                self.assertTrue(headers["www-authenticate"].startswith("Basic"))

    async def test_wrong_password_and_unknown_user_have_the_same_error(self) -> None:
        responses: list[tuple[int, bytes]] = []
        for email, password in ((EMAIL, "wrong-password"), ("missing@example.com", PASSWORD)):
            status, body, headers = await request(
                "GET", "/api/login", authorization=basic_authorization(email, password)
            )
            self.assertEqual(status, 401)
            self.assertTrue(headers["www-authenticate"].startswith("Basic"))
            responses.append((status, body))
        self.assertEqual(responses[0], responses[1])

    async def test_public_product_endpoints_need_no_credentials(self) -> None:
        for url in (
            "/api/products/", "/api/products/1", "/api/products/category/manden",
            "/api/products/search?q=mand",
        ):
            with self.subTest(url=url):
                status, _, _ = await request("GET", url)
                self.assertEqual(status, 200)

    async def test_mutations_require_credentials_on_every_request(self) -> None:
        update: dict[str, object] = {
            "name": "Changed", "price": "10.00", "stock": 1,
            "unitCost": "3.25",
            "reorderThreshold": 2, "category": "manden",
            "maker": "Testmaker", "description": "Testbeschrijving",
            "isCeremonialItem": False,
        }
        await request("GET", "/api/login", authorization=self.authorization)
        for method in ("POST", "PUT", "DELETE"):
            for authorization in (None, basic_authorization(EMAIL, "wrong-password")):
                with self.subTest(method=method, credentials=authorization is not None):
                    status, _, headers = await request(
                        method, "/api/products/" if method == "POST" else "/api/products/1",
                        update if method != "DELETE" else None,
                        authorization,
                    )
                    self.assertEqual(status, 401)
                    self.assertTrue(headers["www-authenticate"].startswith("Basic"))
        status, body, _ = await request("GET", "/api/products/1")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["name"], "Ndebele mand")

    async def test_sql_injection_in_username_does_not_authenticate(self) -> None:
        status, _, _ = await request(
            "GET", "/api/login", authorization=basic_authorization("' OR 1=1 --", PASSWORD)
        )
        self.assertEqual(status, 401)

    async def test_missing_database_fails_closed(self) -> None:
        self.database_path.unlink()
        status, _, _ = await request("GET", "/api/login", authorization=self.authorization)
        self.assertEqual(status, 503)

    async def test_database_error_does_not_leak_details(self) -> None:
        self.database_path.write_bytes(b"not a SQLite database")
        status, body, _ = await request("GET", "/api/login", authorization=self.authorization)
        self.assertEqual(status, 503)
        self.assertNotIn(str(self.database_path).encode(), body)
        self.assertEqual(json.loads(body), {"detail": "Opslag tijdelijk niet beschikbaar"})

    async def test_plaintext_and_invalid_hashes_cannot_authenticate(self) -> None:
        for invalid_hash in (PASSWORD, "$argon2id$invalid"):
            with self.subTest(hash_format=invalid_hash.startswith("$")):
                self.user_repository.create_admin("Test admin", EMAIL, invalid_hash, replace=True)
                status, _, _ = await request("GET", "/api/login", authorization=self.authorization)
                self.assertEqual(status, 401)

    async def test_replacing_password_revokes_previous_credentials(self) -> None:
        replacement = "New-test-password-456!"
        self.user_repository.create_admin("Test admin", EMAIL, hash_password(replacement), replace=True)
        status, _, _ = await request("GET", "/api/login", authorization=self.authorization)
        self.assertEqual(status, 401)
        status, _, _ = await request(
            "GET", "/api/login", authorization=basic_authorization(EMAIL, replacement)
        )
        self.assertEqual(status, 200)

    async def test_openapi_documents_only_protected_operations_as_basic_auth(self) -> None:
        schema = app.openapi()
        paths = schema["paths"]
        self.assertEqual(paths["/api/login"]["get"]["security"], [{"HTTPBasic": []}])
        for method in ("put", "delete"):
            self.assertEqual(paths["/api/products/{product_id}"][method]["security"], [{"HTTPBasic": []}])
        self.assertNotIn("security", paths["/api/products/{product_id}"]["get"])
        self.assertEqual(
            set(schema["components"]["schemas"]["UserResponse"]["properties"]),
            {"id", "name", "email"},
        )


class PasswordStorageTests(unittest.TestCase):
    def test_hashes_are_salted_and_verify_with_argon2id(self) -> None:
        first = hash_password(PASSWORD)
        second = hash_password(PASSWORD)
        self.assertNotEqual(first, second)
        self.assertTrue(first.startswith("$argon2id$"))
        self.assertTrue(verify_password(PASSWORD, first))
        self.assertFalse(verify_password("incorrect", first))

    def test_admin_creation_does_not_overwrite_existing_credentials(self) -> None:
        with TemporaryDirectory() as directory:
            repository = UserRepository(Database(Path(directory) / "database.db"))
            stored_hash = hash_password(PASSWORD)
            repository.create_admin("Admin", EMAIL, stored_hash)
            with self.assertRaises(ValueError):
                repository.create_admin("Replacement", EMAIL, "other-hash")
            user = repository.get_user_by_email(EMAIL)
            self.assertIsNotNone(user)
            if user is not None:
                self.assertEqual(user.password_hash, stored_hash)
                self.assertNotIn(stored_hash, repr(user))


if __name__ == "__main__":
    unittest.main()
