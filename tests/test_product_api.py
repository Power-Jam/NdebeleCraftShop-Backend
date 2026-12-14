import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import cast
from urllib.parse import urlsplit

from app.database.Database import Database
from app.dependencies import get_database
from app.main import app
from app.repository.ProductRepository import ProductRepository
from app.repository.UserRepository import UserRepository
from app.security.passwords import hash_password
from tests.api_client import basic_authorization, request as api_request
from tests.fixtures import add_test_products


class ProductAPITests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.password_hash = hash_password("Product-test-password-123!")

    def setUp(self) -> None:
        self.auth_directory = TemporaryDirectory()
        self.database = Database(Path(self.auth_directory.name) / "database.db")
        add_test_products(self.database)
        self.repository = ProductRepository(self.database)
        app.dependency_overrides[get_database] = self.get_database
        self.user_repository = UserRepository(self.database)
        self.user_repository.create_admin("Test admin", "admin@example.com", self.password_hash)
        self.authorization = basic_authorization("admin@example.com", "Product-test-password-123!")

    def tearDown(self) -> None:
        del app.dependency_overrides[get_database]
        self.auth_directory.cleanup()

    def get_database(self) -> Database:
        return self.database

    async def request(
        self, method: str, url: str, body: dict[str, object] | None = None
    ) -> tuple[int, bytes]:
        authorization = self.authorization if method in ("POST", "PUT", "DELETE") else None
        status, response_body, _ = await api_request(method, url, body, authorization)
        return status, response_body

    @staticmethod
    def update_body(**changes: object) -> dict[str, object]:
        body: dict[str, object] = {
            "name": "Armband",
            "price": "12.34",
            "unitCost": "3.25",
            "stock": 0,
            "reorderThreshold": 2,
            "category": "sieraden",
            "maker": "Nieuwe maker",
            "description": "Nieuwe beschrijving",
            "isCeremonialItem": False,
            "isMadeToOrder": False,
            "isActive": True,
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

    async def test_public_categories_are_unique_and_sorted(self) -> None:
        status, body = await self.request("GET", "/api/products/categories")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), ["manden", "sieraden"])
        status, body = await self.request(
            "POST", "/api/products/", self.update_body(category="MANDEN")
        )
        self.assertEqual(status, 201, body)
        status, body = await self.request("GET", "/api/products/categories")
        self.assertEqual(status, 200)
        categories = cast(list[str], json.loads(body))
        self.assertEqual([category.casefold() for category in categories], ["manden", "sieraden"])
        for category in categories:
            status, products = await self.request("GET", f"/api/products/category/{category}")
            self.assertEqual(status, 200)
            self.assertTrue(json.loads(products))

    async def test_categories_exclude_inactive_and_deleted_products_and_can_be_empty(self) -> None:
        product = self.repository.get_product(1)
        assert product is not None
        product.isActive = False
        self.repository.update_product(product)
        self.repository.delete_product(3)
        status, body = await self.request("GET", "/api/products/categories?include_inactive=true")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), ["sieraden"])
        self.repository.delete_product(2)
        status, body = await self.request("GET", "/api/products/categories")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), [])

    async def test_get_product_by_id(self) -> None:
        status, body = await self.request("GET", "/api/products/1")
        self.assertEqual(status, 200)
        self.assertEqual(
            json.loads(body),
            {
                "id": 1,
                "name": "Ndebele mand",
                "price": "49.99",
                "unitCost": "0",
                "image": "/api/products/1/image",
                "stock": 10,
                "reorderThreshold": 3,
                "category": "manden",
                "maker": "Testmaker",
                "description": "Testbeschrijving",
                "isCeremonialItem": False,
                "isMadeToOrder": False,
                "isActive": True,
            },
        )

    async def test_update_is_visible_in_subsequent_requests(self) -> None:
        update = self.update_body()
        status, body = await self.request("PUT", "/api/products/1", update)
        self.assertEqual(status, 200)
        self.assertEqual(
            json.loads(body), {"id": 1, "image": "/api/products/1/image", **update}
        )
        status, fetched = await self.request("GET", "/api/products/1")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(fetched), json.loads(body))
        await self.assert_product_ids("/api/products/", [1, 2, 3])
        await self.assert_product_ids("/api/products/category/manden", [3])
        await self.assert_product_ids("/api/products/category/sieraden", [1, 2])
        await self.assert_product_ids("/api/products/search?q=ARMBAND", [1])

    async def test_default_dependencies_share_storage_between_requests(self) -> None:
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

    async def test_admin_can_create_a_product_and_read_it_from_sqlite(self) -> None:
        payload = self.update_body(name="Nieuw product", stock=5)
        status, body = await self.request("POST", "/api/products/", payload)
        self.assertEqual(status, 201)
        created = json.loads(body)
        self.assertEqual(
            {key: value for key, value in created.items() if key not in ("id", "image")},
            payload,
        )
        self.assertEqual(created["image"], f"/api/products/{created['id']}/image")
        status, fetched = await self.request("GET", f"/api/products/{created['id']}")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(fetched), created)

    async def test_ceremonial_item_can_be_created_and_updated(self) -> None:
        status, body = await self.request(
            "POST", "/api/products/", self.update_body(isCeremonialItem=True)
        )
        self.assertEqual(status, 201, body)
        created = json.loads(body)
        self.assertIs(created["isCeremonialItem"], True)
        path = f"/api/products/{created['id']}"
        status, body = await self.request("GET", path)
        self.assertEqual(status, 200)
        self.assertIs(json.loads(body)["isCeremonialItem"], True)
        status, body = await self.request(
            "PUT", path, self.update_body(isCeremonialItem=False)
        )
        self.assertEqual(status, 200, body)
        self.assertIs(json.loads(body)["isCeremonialItem"], False)
        status, body = await self.request("GET", path)
        self.assertEqual(status, 200)
        self.assertIs(json.loads(body)["isCeremonialItem"], False)

    async def test_made_to_order_ignores_stock_and_can_switch_back(self) -> None:
        payload = self.update_body(isMadeToOrder=True, stock=0)
        status, body = await self.request("POST", "/api/products/", payload)
        self.assertEqual(status, 201, body)
        created = json.loads(body)
        self.assertIs(created["isMadeToOrder"], True)
        self.assertEqual(created["stock"], 0)
        path = f"/api/products/{created['id']}"
        status, body = await self.request(
            "PUT", path, self.update_body(isMadeToOrder=True, stock=123)
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(json.loads(body)["stock"], 0)
        status, body = await self.request("GET", path)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["stock"], 0)
        status, body = await self.request(
            "PUT", path, self.update_body(isMadeToOrder=False, stock=7)
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(json.loads(body)["stock"], 7)
        self.assertIs(json.loads(body)["isMadeToOrder"], False)

    async def test_made_to_order_validation_does_not_change_product(self) -> None:
        payloads = [
            self.update_body(isMadeToOrder=False, stock=None),
            self.update_body(isMadeToOrder=True, stock=None),
            self.update_body(isMadeToOrder="true"),
            self.update_body(isMadeToOrder=1),
            self.update_body(isMadeToOrder=None),
        ]
        missing_stock = self.update_body()
        del missing_stock["stock"]
        payloads.append(missing_stock)
        missing_stock_made_to_order = self.update_body(isMadeToOrder=True)
        del missing_stock_made_to_order["stock"]
        payloads.append(missing_stock_made_to_order)
        for payload in payloads:
            status, body = await self.request("PUT", "/api/products/1", payload)
            self.assertEqual(status, 422, body)
        status, body = await self.request("GET", "/api/products/1")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["stock"], 10)
        self.assertIs(json.loads(body)["isMadeToOrder"], False)

    async def test_inactive_products_are_hidden_publicly_and_visible_to_admin(self) -> None:
        status, body = await self.request(
            "PUT", "/api/products/1", self.update_body(isActive=False)
        )
        self.assertEqual(status, 200, body)
        self.assertIs(json.loads(body)["isActive"], False)
        self.assertEqual(json.loads(body)["image"], "/api/admin/products/1/image")
        await self.assert_product_ids("/api/products/", [2, 3])
        await self.assert_product_ids("/api/products/?include_inactive=true", [2, 3])
        await self.assert_product_ids("/api/products/category/sieraden", [2])
        await self.assert_product_ids("/api/products/search?q=Armband", [])
        for path in ("/api/products/1", "/api/products/1/image"):
            status, _ = await self.request("GET", path)
            self.assertEqual(status, 404)
        for path in ("/api/admin/products/", "/api/admin/products/1"):
            status, body, _ = await api_request("GET", path, authorization=self.authorization)
            self.assertEqual(status, 200, body)
            if path.endswith("/1"):
                self.assertIs(json.loads(body)["isActive"], False)
            else:
                self.assertEqual([p["id"] for p in json.loads(body)], [1, 2, 3])

    async def test_admin_product_routes_require_authentication(self) -> None:
        for path in ("/api/admin/products/", "/api/admin/products/1", "/api/admin/products/1/image"):
            for authorization in (None, basic_authorization("admin@example.com", "wrong")):
                status, _, _ = await api_request("GET", path, authorization=authorization)
                self.assertEqual(status, 401)

    async def test_inactive_product_can_be_created_reactivated_and_deleted(self) -> None:
        status, body = await self.request(
            "POST", "/api/products/", self.update_body(isActive=False)
        )
        self.assertEqual(status, 201, body)
        product_id = json.loads(body)["id"]
        status, _ = await self.request("GET", f"/api/products/{product_id}")
        self.assertEqual(status, 404)
        status, body = await self.request(
            "PUT", f"/api/products/{product_id}", self.update_body(isActive=True)
        )
        self.assertEqual(status, 200, body)
        self.assertIs(json.loads(body)["isActive"], True)
        status, _ = await self.request("GET", f"/api/products/{product_id}")
        self.assertEqual(status, 200)
        status, _ = await self.request("DELETE", f"/api/products/{product_id}")
        self.assertEqual(status, 204)
        status, _, _ = await api_request(
            "GET", f"/api/admin/products/{product_id}", authorization=self.authorization
        )
        self.assertEqual(status, 404)
        status, body, _ = await api_request(
            "GET", "/api/admin/products/", authorization=self.authorization
        )
        self.assertEqual(status, 200)
        self.assertNotIn(product_id, [p["id"] for p in json.loads(body)])

    async def test_active_flag_requires_boolean(self) -> None:
        for value in (None, "false", 1):
            status, body = await self.request(
                "PUT", "/api/products/1", self.update_body(isActive=value)
            )
            self.assertEqual(status, 422, body)
        status, body = await self.request("GET", "/api/products/1")
        self.assertEqual(status, 200)
        self.assertIs(json.loads(body)["isActive"], True)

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
        missing_maker = self.update_body()
        del missing_maker["maker"]
        missing_description = self.update_body()
        del missing_description["description"]
        missing_ceremonial = self.update_body()
        del missing_ceremonial["isCeremonialItem"]
        missing_unit_cost = self.update_body()
        del missing_unit_cost["unitCost"]
        invalid_updates: list[dict[str, object]] = [
            self.update_body(price="-0.01"),
            self.update_body(price="not-a-price"),
            self.update_body(unitCost="-0.01"),
            self.update_body(unitCost="not-a-cost"),
            self.update_body(unitCost=None),
            missing_unit_cost,
            self.update_body(stock=-1),
            self.update_body(stock=1.5),
            self.update_body(reorderThreshold=-1),
            self.update_body(reorderThreshold=1.5),
            self.update_body(reorderThreshold="not-an-integer"),
            missing_threshold,
            missing_maker,
            missing_description,
            missing_ceremonial,
            self.update_body(isCeremonialItem=None),
            self.update_body(isCeremonialItem="false"),
            self.update_body(isCeremonialItem=1),
            self.update_body(maker="   "),
            self.update_body(description=""),
            self.update_body(maker=None),
            self.update_body(description=None),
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
        self.assertEqual(response_schema["$ref"], "#/components/schemas/ProductResponse")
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
        variables.update({
            "adminEmail": "admin@example.com",
            "adminPassword": "Product-test-password-123!",
            "productName": "Testproduct", "productPrice": "12.50",
            "productUnitCost": "4.25",
            "productStock": "8", "reorderThreshold": "2", "category": "Testcategorie",
            "productMaker": "Testmaker", "productDescription": "Testbeschrijving",
            "isCeremonialItem": "false",
            "isMadeToOrder": "false",
            "isActive": "true",
            "customerName": "Testklant", "customerEmail": "klant@example.com", "province": "Gauteng",
            "addressLine1": "Teststraat 1", "addressLine2": "", "suburb": "",
            "city": "Pretoria", "postalCode": "0083",
        })
        items = [item for folder in collection["item"] for item in folder["item"]
                 if folder["name"] == "API"]
        self.assertEqual(len(items), 17)
        for item in items:
            with self.subTest(request=item["name"]):
                request = item["request"]
                url: str = request["url"]["raw"]
                for key, value in variables.items():
                    url = url.replace("{{" + key + "}}", value)
                self.assertNotIn("{{", url)
                self.assertTrue(urlsplit(url).path.startswith("/api/"))
                authorization = None
                if request.get("auth", {}).get("type") == "basic":
                    self.assertEqual(request["auth"]["type"], "basic")
                    credentials = {
                        field["key"]: field["value"] for field in request["auth"]["basic"]
                    }
                    for key, value in variables.items():
                        credentials = {
                            field: credential.replace("{{" + key + "}}", value)
                            for field, credential in credentials.items()
                        }
                    authorization = basic_authorization(
                        credentials["username"], credentials["password"]
                    )
                payload = None
                if "body" in request:
                    raw: str = request["body"]["raw"]
                    for key, value in variables.items():
                        raw = raw.replace("{{" + key + "}}", value)
                    payload = json.loads(raw)
                status, response_body, _ = await api_request(request["method"], url, payload, authorization)
                expected_status = {"POST": 201, "DELETE": 204}.get(request["method"], 200)
                self.assertEqual(status, expected_status)
                if request["method"] == "POST" and urlsplit(url).path == "/api/products/":
                    variables["productId"] = str(json.loads(response_body)["id"])
                    variables["search"] = json.loads(response_body)["name"]
                if request["method"] == "POST" and urlsplit(url).path == "/api/orders/":
                    variables["orderId"] = str(json.loads(response_body)["id"])
        status, _ = await self.request("GET", f"/api/products/{variables['productId']}")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
