import json
import unittest
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from app.database.Database import Database
from app.dependencies import get_database
from app.dto.CeremonialOrderResponse import CeremonialOrderResponse
from app.main import app
from app.repository.CeremonialOrderRepository import CeremonialOrderRepository
from app.repository.ProductRepository import ProductRepository
from app.repository.UserRepository import UserRepository
from app.security.passwords import hash_password
from tests.api_client import basic_authorization, request
from tests.fixtures import add_test_products


class CeremonialOrderTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.password_hash = hash_password("Ceremonial-test-password")

    def setUp(self) -> None:
        self.directory = TemporaryDirectory()
        self.path = Path(self.directory.name) / "database.db"
        self.database = Database(self.path)
        add_test_products(self.database)
        self.products = ProductRepository(self.database)
        self.product = self.products.create_product(
            "Ceremonial sample", Decimal("100.00"), 2, 1, "Ceremonial",
            "Testmaker", "Testbeschrijving", isCeremonialItem=True,
        )
        UserRepository(self.database).create_admin(
            "Admin", "admin@example.com", self.password_hash
        )
        self.authorization = basic_authorization("admin@example.com", "Ceremonial-test-password")
        app.dependency_overrides[get_database] = lambda: self.database

    def tearDown(self) -> None:
        del app.dependency_overrides[get_database]
        self.directory.cleanup()

    def payload(self, **changes: object) -> dict[str, object]:
        body: dict[str, object] = {
            "name": "Demo Customer", "email": "customer@example.com",
            "reason": "I would like to discuss purchasing this item for a ceremony.",
            "product_id": self.product.id, "quantity": 3,
        }
        body.update(changes)
        return body

    async def create(self, **changes: object) -> CeremonialOrderResponse:
        status, body, _ = await request("POST", "/api/ceremonial-orders/", self.payload(**changes))
        self.assertEqual(status, 201, body)
        return CeremonialOrderResponse.model_validate_json(body)

    async def test_guest_submission_is_separate_from_orders_and_does_not_reserve_stock(self) -> None:
        before = datetime.now(UTC)
        created = await self.create(name=" Demo Customer ", quantity=100)
        self.assertEqual(created.name, "Demo Customer")
        self.assertEqual(created.email, "customer@example.com")
        self.assertEqual(created.product_id, self.product.id)
        self.assertEqual(created.product_name, self.product.name)
        self.assertEqual(created.quantity, 100)
        self.assertEqual(created.status, "pending")
        self.assertTrue(before <= created.created_at <= datetime.now(UTC))
        self.assertIsNotNone(created.created_at.utcoffset())
        self.assertEqual(self.products.get_product(self.product.id), self.product)
        with self.database.connect() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM orders").fetchone()[0], 0)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM order_items").fetchone()[0], 0)
        status, body, _ = await request("GET", "/api/orders/", authorization=self.authorization)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), [])

    async def test_admin_can_read_list_and_detail_newest_first(self) -> None:
        first = await self.create()
        second = await self.create(name="Second customer")
        status, body, _ = await request(
            "GET", "/api/ceremonial-orders/", authorization=self.authorization
        )
        self.assertEqual(status, 200)
        self.assertEqual([row["id"] for row in json.loads(body)], [second.id, first.id])
        status, body, _ = await request(
            "GET", f"/api/ceremonial-orders/{first.id}", authorization=self.authorization
        )
        self.assertEqual(status, 200)
        self.assertEqual(CeremonialOrderResponse.model_validate_json(body), first)

    async def test_list_and_detail_are_private(self) -> None:
        created = await self.create()
        for path in ("/api/ceremonial-orders/", f"/api/ceremonial-orders/{created.id}"):
            for authorization in (None, basic_authorization("admin@example.com", "wrong")):
                status, body, _ = await request("GET", path, authorization=authorization)
                self.assertEqual(status, 401)
                self.assertNotIn(b"customer@example.com", body)
                self.assertNotIn(created.reason.encode(), body)

    async def test_validation_rejects_missing_invalid_and_forged_fields(self) -> None:
        payloads = [
            self.payload(name="  "), self.payload(email="invalid"),
            self.payload(reason="  "), self.payload(reason="x" * 4001),
            self.payload(quantity=0), self.payload(quantity=-1),
            self.payload(quantity=1.5), self.payload(quantity=True),
            self.payload(quantity=2**63), self.payload(product_id=0),
            self.payload(product_id="4"), self.payload(product_name="Forged name"),
            self.payload(created_at="2000-01-01T00:00:00Z"), self.payload(status="completed"),
        ]
        for field in ("name", "email", "reason", "product_id", "quantity"):
            missing = self.payload()
            del missing[field]
            payloads.append(missing)
        for payload in payloads:
            status, body, _ = await request("POST", "/api/ceremonial-orders/", payload)
            self.assertEqual(status, 422, body)
        self.assertEqual(CeremonialOrderRepository(self.database).get_orders(), [])

    async def test_regular_products_are_rejected(self) -> None:
        status, body, _ = await request(
            "POST", "/api/ceremonial-orders/", self.payload(product_id=1)
        )
        self.assertEqual(status, 409, body)
        self.assertEqual(CeremonialOrderRepository(self.database).get_orders(), [])

    async def test_missing_inactive_and_deleted_products_are_rejected(self) -> None:
        status, _, _ = await request(
            "POST", "/api/ceremonial-orders/", self.payload(product_id=999)
        )
        self.assertEqual(status, 404)
        self.product.isActive = False
        self.products.update_product(self.product)
        status, _, _ = await request("POST", "/api/ceremonial-orders/", self.payload())
        self.assertEqual(status, 404)
        self.product.isActive = True
        self.products.update_product(self.product)
        self.products.delete_product(self.product.id)
        status, _, _ = await request("POST", "/api/ceremonial-orders/", self.payload())
        self.assertEqual(status, 404)
        self.assertEqual(CeremonialOrderRepository(self.database).get_orders(), [])

    async def test_made_to_order_requests_are_allowed_without_stock(self) -> None:
        self.product.isMadeToOrder = True
        self.product.stock = 0
        self.products.update_product(self.product)
        created = await self.create(quantity=12)
        self.assertEqual(created.quantity, 12)
        self.assertEqual(self.products.get_product(self.product.id), self.product)

    async def test_regular_checkout_cannot_bypass_ceremonial_form(self) -> None:
        payload: dict[str, object] = {
            "name": "Customer", "email": "customer@example.com",
            "address_line1": "1 Sample Street", "city": "Pretoria",
            "province": "Gauteng", "postal_code": "0083",
            "products": [{"product_id": 1, "quantity": 2},
                         {"product_id": self.product.id, "quantity": 1}],
        }
        status, body, _ = await request("POST", "/api/orders/", payload)
        self.assertEqual(status, 409, body)
        regular = self.products.get_product(1)
        assert regular is not None
        self.assertEqual(regular.stock, 10)
        with self.database.connect() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM orders").fetchone()[0], 0)

    async def test_snapshot_and_request_survive_product_changes_and_database_reopening(self) -> None:
        created = await self.create()
        self.product.name = "New name"
        self.products.update_product(self.product)
        self.products.delete_product(self.product.id)
        reopened = CeremonialOrderRepository(Database(self.path)).get_order(created.id)
        self.assertEqual(reopened.product_name, "Ceremonial sample")
        self.assertEqual(reopened.reason, created.reason)
        self.assertEqual(reopened.created_at, created.created_at)
        status, body, _ = await request(
            "GET", f"/api/ceremonial-orders/{created.id}", authorization=self.authorization
        )
        self.assertEqual(status, 200)
        self.assertEqual(CeremonialOrderResponse.model_validate_json(body), created)

    async def test_unknown_and_invalid_request_ids(self) -> None:
        for value, expected in (("999", 404), ("0", 422), ("bad", 422), (str(2**63), 422)):
            status, body, _ = await request(
                "GET", "/api/ceremonial-orders/" + value, authorization=self.authorization
            )
            self.assertEqual(status, expected, body)

    async def test_admin_can_delete_only_the_selected_request(self) -> None:
        first = await self.create()
        second = await self.create(name="Second customer")
        status, body, _ = await request(
            "DELETE", f"/api/ceremonial-orders/{first.id}", authorization=self.authorization
        )
        self.assertEqual(status, 204)
        self.assertEqual(body, b"")
        for method in ("GET", "DELETE"):
            status, _, _ = await request(
                method, f"/api/ceremonial-orders/{first.id}", authorization=self.authorization
            )
            self.assertEqual(status, 404)
        remaining = CeremonialOrderRepository(Database(self.path)).get_orders()
        self.assertEqual([order.id for order in remaining], [second.id])
        self.assertEqual(self.products.get_product(self.product.id), self.product)

    async def test_delete_requires_admin_and_valid_id(self) -> None:
        created = await self.create()
        for authorization in (None, basic_authorization("admin@example.com", "wrong")):
            status, _, _ = await request(
                "DELETE", f"/api/ceremonial-orders/{created.id}", authorization=authorization
            )
            self.assertEqual(status, 401)
        self.assertEqual(len(CeremonialOrderRepository(self.database).get_orders()), 1)
        for value, expected in (("999", 404), ("0", 422), ("bad", 422), (str(2**63), 422)):
            status, body, _ = await request(
                "DELETE", "/api/ceremonial-orders/" + value, authorization=self.authorization
            )
            self.assertEqual(status, expected, body)

    async def test_status_updates_preserve_request_stock_and_history(self) -> None:
        created = await self.create()
        original = created.model_dump(exclude={"status"})
        for value in ("contacted", "closed", "closed", "pending"):
            status, body, _ = await request(
                "PATCH", f"/api/ceremonial-orders/{created.id}/status",
                {"status": value}, self.authorization,
            )
            self.assertEqual(status, 200, body)
            updated = CeremonialOrderResponse.model_validate_json(body)
            self.assertEqual(updated.status, value)
            self.assertEqual(updated.model_dump(exclude={"status"}), original)
            persisted = CeremonialOrderRepository(Database(self.path)).get_order(created.id)
            self.assertEqual(persisted.status, value)
        self.assertEqual(self.products.get_product(self.product.id), self.product)
        self.assertEqual(len(CeremonialOrderRepository(self.database).get_orders()), 1)
        with self.database.connect() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM orders").fetchone()[0], 0)

    async def test_admin_can_filter_by_each_ceremonial_status(self) -> None:
        first = await self.create()
        second = await self.create()
        third = await self.create()
        for order_id, value in ((second.id, "contacted"), (third.id, "closed")):
            status, body, _ = await request(
                "PATCH", f"/api/ceremonial-orders/{order_id}/status",
                {"status": value}, self.authorization,
            )
            self.assertEqual(status, 200, body)
        for value, expected_id in (("pending", first.id), ("contacted", second.id), ("closed", third.id)):
            status, body, _ = await request(
                "GET", "/api/ceremonial-orders/?status=" + value, authorization=self.authorization
            )
            self.assertEqual(status, 200)
            self.assertEqual([row["id"] for row in json.loads(body)], [expected_id])
        status, body, _ = await request(
            "GET", "/api/ceremonial-orders/", authorization=self.authorization
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(body)), 3)

    async def test_status_updates_require_admin_and_valid_input(self) -> None:
        created = await self.create()
        path = f"/api/ceremonial-orders/{created.id}/status"
        for authorization in (None, basic_authorization("admin@example.com", "wrong")):
            status, _, _ = await request("PATCH", path, {"status": "closed"}, authorization)
            self.assertEqual(status, 401)
        invalid_bodies: list[dict[str, object]] = [
            {}, {"status": "completed"}, {"status": None},
            {"status": "closed", "name": "Changed"},
        ]
        for body in invalid_bodies:
            status, response, _ = await request("PATCH", path, body, self.authorization)
            self.assertEqual(status, 422, response)
        for value, expected in (("999", 404), ("0", 422), ("bad", 422), (str(2**63), 422)):
            status, body, _ = await request(
                "PATCH", f"/api/ceremonial-orders/{value}/status", {"status": "closed"}, self.authorization
            )
            self.assertEqual(status, expected, body)
        status, _, _ = await request(
            "GET", "/api/ceremonial-orders/?status=completed", authorization=self.authorization
        )
        self.assertEqual(status, 422)
        self.assertEqual(CeremonialOrderRepository(self.database).get_order(created.id).status, "pending")

    async def test_existing_ceremonial_requests_get_pending_during_schema_upgrade(self) -> None:
        created = await self.create()
        with self.database.connect() as connection:
            connection.execute("ALTER TABLE ceremonial_orders DROP COLUMN status")
        Database(self.path)
        reopened = CeremonialOrderRepository(Database(self.path)).get_order(created.id)
        self.assertEqual(CeremonialOrderResponse.model_validate(reopened), created)
        self.assertEqual(reopened.status, "pending")

    async def test_postman_ceremonial_requests_match_api(self) -> None:
        path = Path(__file__).resolve().parents[1] / "postman/NdebeleCraftShop.postman_collection.json"
        collection = json.loads(path.read_text(encoding="utf-8"))
        folder = next(folder for folder in collection["item"] if folder["name"] == "Ceremonial orders")
        variables = {
            "baseUrl": "http://testserver", "customerName": "Customer",
            "customerEmail": "customer@example.com", "ceremonialReason": "For a ceremony",
            "ceremonialProductId": str(self.product.id), "ceremonialQuantity": "2",
            "ceremonialStatus": "contacted",
        }
        for item in folder["item"]:
            config = item["request"]
            url: str = config["url"]["raw"]
            raw: str = config.get("body", {}).get("raw", "")
            for key, value in variables.items():
                url = url.replace("{{" + key + "}}", value)
                raw = raw.replace("{{" + key + "}}", value)
            body = json.loads(raw) if raw else None
            authorization = self.authorization if config["auth"]["type"] == "basic" else None
            status, response, _ = await request(config["method"], url, body, authorization)
            expected_status = {"POST": 201, "DELETE": 204}.get(config["method"], 200)
            self.assertEqual(status, expected_status, response)
            if config["method"] == "POST":
                variables["ceremonialOrderId"] = str(json.loads(response)["id"])
