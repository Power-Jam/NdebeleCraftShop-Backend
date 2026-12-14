import json
import sqlite3
import unittest
from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image

from app.database.Database import Database
from app.dependencies import get_database
from app.main import app
from app.repository.ProductRepository import ProductRepository
from app.repository.UserRepository import UserRepository
from app.security.passwords import hash_password
from app.service.ProductService import MAX_IMAGE_BYTES
from tests.api_client import basic_authorization, request
from tests.fixtures import add_test_products


def photo(format: str = "PNG", color: str = "red") -> bytes:
    output = BytesIO()
    with Image.new("RGB", (2, 2), color) as image:
        image.save(output, format=format)
    return output.getvalue()


class ProductImageTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.password_hash = hash_password("Photo-test-password")

    def setUp(self) -> None:
        self.directory = TemporaryDirectory()
        self.path = Path(self.directory.name) / "database.db"
        self.database = Database(self.path)
        add_test_products(self.database)
        UserRepository(self.database).create_admin(
            "Admin", "admin@example.com", self.password_hash
        )
        self.authorization = basic_authorization("admin@example.com", "Photo-test-password")
        app.dependency_overrides[get_database] = lambda: self.database

    def tearDown(self) -> None:
        del app.dependency_overrides[get_database]
        self.directory.cleanup()

    async def upload(
        self, data: bytes, product_id: int = 1, *, authenticated: bool = True
    ) -> tuple[int, bytes, dict[str, str]]:
        # Deliberately misleading MIME and filename: the service checks the bytes.
        payload = (
            b'--photo-boundary\r\nContent-Disposition: form-data; name="file"; '
            b'filename="photo.txt"\r\nContent-Type: text/plain\r\n\r\n'
            + data + b"\r\n--photo-boundary--\r\n"
        )
        return await request(
            "PUT", f"/api/products/{product_id}/image",
            authorization=self.authorization if authenticated else None,
            raw_body=payload, content_type="multipart/form-data; boundary=photo-boundary",
        )

    async def test_upload_download_and_persistence_for_supported_formats(self) -> None:
        for format, media in (("PNG", "image/png"), ("JPEG", "image/jpeg"), ("WEBP", "image/webp")):
            with self.subTest(format=format):
                data = photo(format)
                status, body, _ = await self.upload(data)
                self.assertEqual(status, 200, body)
                self.assertEqual(json.loads(body)["image"], "/api/products/1/image")
                status, body, headers = await request("GET", "/api/products/1/image")
                self.assertEqual(status, 200)
                self.assertEqual(body, data)
                self.assertEqual(headers["content-type"], media)
                self.assertEqual(headers["x-content-type-options"], "nosniff")
                with self.database.connect() as connection:
                    row = connection.execute(
                        "SELECT image_data, image_content_type, typeof(image_data) "
                        "FROM products WHERE id = 1"
                    ).fetchone()
                    self.assertEqual(row, (data, media, "blob"))
                self.assertEqual(ProductRepository(Database(self.path)).get_image(1).data, data)

    async def test_unauthorized_upload_does_not_replace_photo(self) -> None:
        original = photo()
        await self.upload(original)
        status, _, _ = await self.upload(photo(color="blue"), authenticated=False)
        self.assertEqual(status, 401)
        self.assertEqual(ProductRepository(self.database).get_image(1).data, original)

    async def test_replace_and_product_update_preserve_photo(self) -> None:
        await self.upload(photo())
        replacement = photo(color="blue")
        await self.upload(replacement)
        payload: dict[str, object] = {
            "name": "Changed", "price": "10.00", "stock": 9,
            "unitCost": "3.25",
            "reorderThreshold": 2, "category": "Test",
            "maker": "Testmaker", "description": "Testbeschrijving",
            "isCeremonialItem": True,
        }
        status, body, _ = await request(
            "PUT", "/api/products/1", payload, self.authorization
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(json.loads(body)["image"], "/api/products/1/image")
        self.assertEqual(json.loads(body)["name"], "Changed")
        self.assertIs(json.loads(body)["isCeremonialItem"], True)
        self.assertEqual(ProductRepository(self.database).get_image(1).data, replacement)
        status, body, _ = await request("GET", "/api/products/")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)[0]["image"], "/api/products/1/image")

    async def test_invalid_and_oversized_uploads_preserve_existing_photo(self) -> None:
        original = photo()
        await self.upload(original)
        for data, expected in (
            (b"", 400), (b"not an image", 400),
            (b"<svg xmlns='http://www.w3.org/2000/svg'/>", 400),
            (original[:30], 400), (b"x" * (MAX_IMAGE_BYTES + 1), 413),
            (photo("JPEG")[:-10], 400),
        ):
            status, body, _ = await self.upload(data)
            self.assertEqual(status, expected, body)
            self.assertEqual(ProductRepository(self.database).get_image(1).data, original)

    async def test_pixel_limit_preserves_existing_photo(self) -> None:
        original = photo()
        await self.upload(original)
        with patch("app.service.ProductService.MAX_IMAGE_PIXELS", 3):
            status, body, _ = await self.upload(photo(color="blue"))
        self.assertEqual(status, 413, body)
        self.assertEqual(ProductRepository(self.database).get_image(1).data, original)

    async def test_missing_photo_unknown_and_deleted_product(self) -> None:
        status, body, headers = await request("GET", "/api/products/1/image")
        self.assertEqual(status, 200)
        self.assertEqual(headers["content-type"], "image/svg+xml")
        self.assertIn(b"<svg", body)
        self.assertNotIn(b"<text", body)
        with self.database.connect() as connection:
            self.assertIsNone(connection.execute(
                "SELECT image_data FROM products WHERE id = 1"
            ).fetchone()[0])
        status, _, _ = await self.upload(photo(), 999)
        self.assertEqual(status, 404)
        await self.upload(photo())
        ProductRepository(self.database).delete_product(1)
        for method in ("GET", "PUT"):
            result = await self.upload(photo()) if method == "PUT" else (
                await request("GET", "/api/products/1/image")
            )
            self.assertEqual(result[0], 404)

    async def test_admin_can_manage_inactive_product_photo(self) -> None:
        repository = ProductRepository(self.database)
        product = repository.get_product(1)
        assert product is not None
        product.isActive = False
        repository.update_product(product)
        data = photo()
        status, body, _ = await self.upload(data)
        self.assertEqual(status, 200, body)
        self.assertEqual(json.loads(body)["image"], "/api/admin/products/1/image")
        status, _, _ = await request("GET", "/api/products/1/image")
        self.assertEqual(status, 404)
        status, body, _ = await request(
            "GET", "/api/admin/products/1/image", authorization=self.authorization
        )
        self.assertEqual(status, 200)
        self.assertEqual(body, data)
        product.isActive = True
        repository.update_product(product)
        status, body, _ = await request("GET", "/api/products/1/image")
        self.assertEqual(status, 200)
        self.assertEqual(body, data)

    async def test_missing_file_and_invalid_ids_are_rejected(self) -> None:
        status, _, _ = await request(
            "PUT", "/api/products/1/image", authorization=self.authorization
        )
        self.assertEqual(status, 422)
        for product_id in (0, -1, 2**63):
            status, _, _ = await self.upload(photo(), product_id)
            self.assertEqual(status, 422)

    async def test_postman_photo_requests_use_actual_routes(self) -> None:
        path = Path(__file__).resolve().parents[1] / "postman/NdebeleCraftShop.postman_collection.json"
        collection = json.loads(path.read_text(encoding="utf-8"))
        folder = next(folder for folder in collection["item"] if folder["name"] == "Product photos")
        for item in folder["item"]:
            config = item["request"]
            url = config["url"]["raw"].replace("{{baseUrl}}", "").replace("{{productId}}", "1")
            self.assertEqual(url, "/api/products/1/image")
            if config["method"] == "PUT":
                self.assertEqual(config["auth"]["type"], "basic")
                self.assertEqual(config["body"]["formdata"][0]["key"], "file")
                result = await self.upload(photo())
            else:
                result = await request(config["method"], url)
            self.assertEqual(result[0], 200, result[1])


class ProductImageMigrationTests(unittest.TestCase):
    def test_existing_product_is_preserved_and_migration_is_repeatable(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "database.db"
            with closing(sqlite3.connect(path)) as connection, connection:
                connection.execute(
                    "CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT, price TEXT, "
                    "image TEXT NOT NULL, stock INTEGER, reorder_threshold INTEGER, "
                    "category TEXT, is_deleted INTEGER DEFAULT 0)"
                )
                connection.execute(
                    "INSERT INTO products VALUES (1, 'Original', '12.50', 'old.jpg', 5, 2, 'Test', 0)"
                )
            Database(path)
            database = Database(path)
            product = ProductRepository(database).get_product(1)
            self.assertIsNotNone(product)
            if product is not None:
                self.assertEqual(product.name, "Original")
                self.assertEqual(product.stock, 5)
                self.assertEqual(product.image, "/api/products/1/image")
                self.assertEqual(product.maker, "")
                self.assertEqual(product.description, "")
                self.assertIs(product.isCeremonialItem, False)
                self.assertIs(product.isMadeToOrder, False)
                self.assertIs(product.isActive, True)
                self.assertEqual(product.unitCost, 0)
            with database.connect() as connection:
                self.assertEqual(connection.execute("SELECT image FROM products").fetchone()[0], "old.jpg")
