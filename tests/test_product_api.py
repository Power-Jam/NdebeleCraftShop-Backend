import json
import unittest
from pathlib import Path
from typing import cast
from urllib.parse import urlsplit

from starlette.types import Message, Scope

from app.dependencies import get_product_repository
from app.main import app
from app.repository.ProductRepository import ProductRepository


class ProductAPITests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.repository = ProductRepository()
        app.dependency_overrides[get_product_repository] = self.get_repository

    def tearDown(self) -> None:
        del app.dependency_overrides[get_product_repository]

    def get_repository(self) -> ProductRepository:
        return self.repository

    async def request(
        self, method: str, url: str, body: dict[str, object] | None = None
    ) -> tuple[int, bytes]:
        parts = urlsplit(url)
        messages: list[Message] = []
        payload = b"" if body is None else json.dumps(body).encode()
        received = False

        async def receive() -> Message:
            nonlocal received
            if received:
                return {"type": "http.disconnect"}
            received = True
            return {"type": "http.request", "body": payload, "more_body": False}

        async def send(message: Message) -> None:
            messages.append(message)

        headers = [(b"accept", b"application/json")]
        if body is not None:
            headers.append((b"content-type", b"application/json"))
        scope: Scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": parts.path,
            "raw_path": parts.path.encode(),
            "root_path": "",
            "query_string": parts.query.encode(),
            "headers": headers,
            "client": ("127.0.0.1", 12345),
            "server": ("testserver", 80),
        }
        await app(scope, receive, send)
        status = next(
            cast(int, message["status"])
            for message in messages
            if message["type"] == "http.response.start"
        )
        response_body = b"".join(
            cast(bytes, message.get("body", b""))
            for message in messages
            if message["type"] == "http.response.body"
        )
        return status, response_body

    @staticmethod
    def update_body(**changes: object) -> dict[str, object]:
        body: dict[str, object] = {
            "name": "Armband",
            "price": "12.34",
            "image": "armband.jpg",
            "stock": 0,
            "reorderThreshold": 2,
            "category": "sieraden",
        }
        body.update(changes)
        return body

    async def assert_product_ids(self, url: str, expected_ids: list[int]) -> None:
        status, body = await self.request("GET", url)
        self.assertEqual(status, 200, body)
        products = cast(list[dict[str, object]], json.loads(body))
        self.assertCountEqual([product["id"] for product in products], expected_ids)

    async def test_existing_lists_filters_and_search(self) -> None:
        await self.assert_product_ids("/api/products/", [1, 2, 3])
        await self.assert_product_ids("/api/products/category/MANDEN", [1, 3])
        await self.assert_product_ids("/api/products/search?q=%20KETTING%20", [2])
        await self.assert_product_ids("/api/products/search?q=missing", [])

    async def test_get_product_by_id(self) -> None:
        status, body = await self.request("GET", "/api/products/1")
        self.assertEqual(status, 200)
        self.assertEqual(
            json.loads(body),
            {
                "id": 1,
                "name": "Ndebele mand",
                "price": "49.99",
                "image": "mand.jpg",
                "stock": 10,
                "reorderThreshold": 3,
                "category": "manden",
            },
        )

    async def test_update_is_visible_in_subsequent_requests(self) -> None:
        update = self.update_body()
        status, body = await self.request("PUT", "/api/products/1", update)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"id": 1, **update})
        status, fetched = await self.request("GET", "/api/products/1")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(fetched), json.loads(body))
        await self.assert_product_ids("/api/products/", [1, 2, 3])
        await self.assert_product_ids("/api/products/category/manden", [3])
        await self.assert_product_ids("/api/products/category/sieraden", [1, 2])
        await self.assert_product_ids("/api/products/search?q=ARMBAND", [1])

    async def test_default_dependencies_share_storage_between_requests(self) -> None:
        del app.dependency_overrides[get_product_repository]
        get_product_repository.cache_clear()
        try:
            status, _ = await self.request(
                "PUT", "/api/products/1", self.update_body(name="Gedeeld product")
            )
            self.assertEqual(status, 200)
            status, body = await self.request("GET", "/api/products/1")
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["name"], "Gedeeld product")
            status, _ = await self.request("DELETE", "/api/products/1")
            self.assertEqual(status, 204)
            status, _ = await self.request("GET", "/api/products/1")
            self.assertEqual(status, 404)
        finally:
            get_product_repository.cache_clear()
            app.dependency_overrides[get_product_repository] = self.get_repository

    async def test_delete_removes_product_and_returns_no_body(self) -> None:
        status, body = await self.request("DELETE", "/api/products/1")
        self.assertEqual(status, 204)
        self.assertEqual(body, b"")
        status, _ = await self.request("GET", "/api/products/1")
        self.assertEqual(status, 404)
        await self.assert_product_ids("/api/products/", [2, 3])
        await self.assert_product_ids("/api/products/category/manden", [3])
        await self.assert_product_ids("/api/products/search?q=Ndebele", [])
        status, _ = await self.request("DELETE", "/api/products/1")
        self.assertEqual(status, 404)

    async def test_unknown_ids_return_404_without_creating_product(self) -> None:
        for method in ("GET", "PUT", "DELETE"):
            with self.subTest(method=method):
                update = self.update_body() if method == "PUT" else None
                status, body = await self.request(method, "/api/products/999", update)
                self.assertEqual(status, 404)
                self.assertEqual(
                    json.loads(body), {"detail": "Product 999 niet gevonden"}
                )
        await self.assert_product_ids("/api/products/", [1, 2, 3])

    async def test_invalid_updates_do_not_change_stored_product(self) -> None:
        missing_threshold = self.update_body()
        del missing_threshold["reorderThreshold"]
        invalid_updates = [
            self.update_body(price="-0.01"),
            self.update_body(price="not-a-price"),
            self.update_body(stock=-1),
            self.update_body(stock=1.5),
            self.update_body(reorderThreshold=-1),
            self.update_body(reorderThreshold=1.5),
            self.update_body(reorderThreshold="not-an-integer"),
            missing_threshold,
            self.update_body(name="   "),
            self.update_body(category=""),
            self.update_body(id=2),
            {"name": "Missing required fields"},
        ]
        for update in invalid_updates:
            with self.subTest(update=update):
                status, _ = await self.request("PUT", "/api/products/1", update)
                self.assertEqual(status, 422)
        status, body = await self.request("GET", "/api/products/1")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["name"], "Ndebele mand")
        self.assertEqual(json.loads(body)["stock"], 10)
        self.assertEqual(json.loads(body)["reorderThreshold"], 3)

    async def test_invalid_ids_and_search_are_validated(self) -> None:
        for method in ("GET", "PUT", "DELETE"):
            with self.subTest(method=method):
                update = self.update_body() if method == "PUT" else None
                status, _ = await self.request(method, "/api/products/not-an-id", update)
                self.assertEqual(status, 422)
        for query in ("", "?q=", "?q=%20%20"):
            with self.subTest(query=query):
                status, _ = await self.request("GET", "/api/products/search" + query)
                self.assertEqual(status, 422)

    async def test_api_prefix_and_documentation_routes(self) -> None:
        for path in ("/products/", "/products/1", "/openapi.json", "/docs", "/redoc"):
            with self.subTest(path=path):
                status, _ = await self.request("GET", path)
                self.assertEqual(status, 404)
        status, body = await self.request("GET", "/api/openapi.json")
        self.assertEqual(status, 200)
        schema = json.loads(body)
        self.assertTrue(all(path.startswith("/api/") for path in schema["paths"]))
        response_schema = schema["paths"]["/api/products/{product_id}"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
        self.assertEqual(response_schema["$ref"], "#/components/schemas/ProductResponseDTO")
        status, _ = await self.request("GET", "/api/redoc")
        self.assertEqual(status, 200)

    async def test_postman_requests_match_the_api(self) -> None:
        collection_path = (
            Path(__file__).resolve().parents[1]
            / "postman"
            / "NdebeleCraftShop.postman_collection.json"
        )
        collection = json.loads(collection_path.read_text(encoding="utf-8"))
        variables = {
            variable["key"]: variable["value"]
            for variable in collection["variable"]
        }
        items = collection["item"][0]["item"]
        self.assertEqual(len(items), 6)
        for item in items:
            with self.subTest(request=item["name"]):
                request = item["request"]
                url: str = request["url"]["raw"]
                for key, value in variables.items():
                    url = url.replace("{{" + key + "}}", value)
                self.assertNotIn("{{", url)
                self.assertTrue(urlsplit(url).path.startswith("/api/"))
                payload = (
                    json.loads(request["body"]["raw"])
                    if "body" in request
                    else None
                )
                status, _ = await self.request(request["method"], url, payload)
                expected_status = 204 if request["method"] == "DELETE" else 200
                self.assertEqual(status, expected_status)
        status, _ = await self.request("GET", "/api/products/1")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
