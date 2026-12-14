import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier

from app.database.Database import Database
from app.dependencies import get_database
from app.domain.enum.OrderStatusEnum import OrderStatus
from app.dto.OrderCreateRequest import OrderCreateRequest
from app.dto.OrderResponse import OrderResponse
from app.dto.OrderStatusUpdateRequest import OrderStatusUpdateRequest
from app.dto.ProductResponse import ProductResponse
from app.exception.InsufficientStockException import InsufficientStock
from app.main import app
from app.repository.OrderRepository import OrderRepository
from app.repository.ProductRepository import ProductRepository
from app.repository.UserRepository import UserRepository
from app.security.passwords import hash_password
from app.service.OrderService import OrderService
from tests.api_client import basic_authorization, request
from tests.fixtures import add_test_products


class OrderAPITests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.password_hash = hash_password("Order-test-password-123!")

    def setUp(self) -> None:
        self.directory = TemporaryDirectory()
        self.shop_path = Path(self.directory.name) / "database.db"
        self.database = Database(self.shop_path)
        add_test_products(self.database)
        self.users = UserRepository(self.database)
        self.users.create_admin("Admin", "admin@example.com", self.password_hash)
        self.authorization = basic_authorization("admin@example.com", "Order-test-password-123!")
        app.dependency_overrides[get_database] = self.get_database

    def tearDown(self) -> None:
        del app.dependency_overrides[get_database]
        self.directory.cleanup()

    def get_database(self) -> Database:
        return self.database

    @staticmethod
    def create_body(**changes: object) -> dict[str, object]:
        body: dict[str, object] = {
            "name": "Jan", "email": "jan@example.com", "province": "Gauteng",
            "address_line1": "Teststraat 1", "city": "Pretoria", "postal_code": "0083",
            "products": [{"product_id": 1, "quantity": 2}],
        }
        body.update(changes)
        return body

    async def create(self, **changes: object) -> OrderResponse:
        status, body, _ = await request("POST", "/api/orders/", self.create_body(**changes))
        self.assertEqual(status, 201, body)
        return OrderResponse.model_validate_json(body)

    async def stock(self, product_id: int) -> int:
        status, body, _ = await request("GET", f"/api/products/{product_id}")
        self.assertEqual(status, 200)
        return ProductResponse.model_validate_json(body).stock

    async def change_status(self, order_id: int, value: str) -> tuple[int, bytes, dict[str, str]]:
        return await request(
            "PATCH", f"/api/orders/{order_id}/status", {"status": value}, self.authorization
        )

    async def test_guest_can_create_pending_order_with_product_snapshots(self) -> None:
        order = await self.create(name=" Jan ")
        self.assertGreater(order.id, 0)
        self.assertEqual(order.status, OrderStatus.PENDING)
        self.assertEqual(order.name, "Jan")
        self.assertEqual(order.products[0].product_id, 1)
        self.assertEqual(order.products[0].quantity, 2)
        self.assertEqual(order.products[0].price, Decimal("49.99"))
        self.assertEqual(order.products[0].name, "Ndebele mand")
        self.assertEqual(await self.stock(1), 8)

    async def test_south_african_address_is_saved_with_leading_postcode_zeroes(self) -> None:
        order = await self.create(address_line2="Unit 2", suburb="Testsuburb")
        self.assertEqual(order.postal_code, "0083")
        self.assertEqual(order.country, "ZA")
        self.assertEqual(order.address_line1, "Teststraat 1")
        self.assertEqual(order.address_line2, "Unit 2")
        self.assertEqual(order.suburb, "Testsuburb")
        self.assertEqual(order.city, "Pretoria")
        self.assertEqual(order.province, "Gauteng")
        status, body, _ = await request("GET", f"/api/orders/{order.id}", authorization=self.authorization)
        self.assertEqual(status, 200)
        self.assertEqual(OrderResponse.model_validate_json(body), order)

    async def test_server_sets_utc_created_at_and_status_changes_preserve_it(self) -> None:
        before = datetime.now(UTC)
        order = await self.create()
        after = datetime.now(UTC)
        self.assertIsNotNone(order.created_at)
        if order.created_at is not None:
            self.assertEqual(order.created_at.utcoffset(), timedelta(0))
            self.assertLessEqual(before, order.created_at)
            self.assertLessEqual(order.created_at, after)
        status, body, _ = await self.change_status(order.id, "completed")
        self.assertEqual(status, 200)
        self.assertEqual(OrderResponse.model_validate_json(body).created_at, order.created_at)
        restored = OrderService(OrderRepository(Database(self.shop_path))).get_order(order.id)
        self.assertEqual(restored.created_at, order.created_at)

    async def test_invalid_south_african_addresses_and_client_timestamps_are_rejected(self) -> None:
        invalid: list[dict[str, object]] = [
            self.create_body(address_line1=" "), self.create_body(city=""),
            self.create_body(province="Unknown province"), self.create_body(country="NL"),
            self.create_body(created_at="2000-01-01T00:00:00Z"),
        ]
        for postcode in ("83", "12345", "ABCD", 83):
            invalid.append(self.create_body(postal_code=postcode))
        for field in ("address_line1", "city", "postal_code"):
            payload = self.create_body()
            del payload[field]
            invalid.append(payload)
        for payload in invalid:
            with self.subTest(payload=payload):
                status, _, _ = await request("POST", "/api/orders/", payload)
                self.assertEqual(status, 422)
        self.assertEqual(await self.stock(1), 10)

    async def test_customer_details_and_status_changes_require_admin(self) -> None:
        order = await self.create()
        cases: tuple[tuple[str, str, dict[str, object] | None], ...] = (
            ("GET", "/api/orders/", None),
            ("GET", f"/api/orders/{order.id}", None),
            ("PATCH", f"/api/orders/{order.id}/status", {"status": "completed"}),
        )
        for method, url, payload in cases:
            for authorization in (None, basic_authorization("admin@example.com", "wrong")):
                with self.subTest(method=method, credentials=authorization is not None):
                    status, body, headers = await request(method, url, payload, authorization)
                    self.assertEqual(status, 401)
                    self.assertIn("www-authenticate", headers)
                    self.assertNotIn(b"jan@example.com", body)
        self.assertEqual(await self.stock(1), 8)

    async def test_admin_can_get_orders_and_filter_by_status(self) -> None:
        first = await self.create()
        second = await self.create()
        status, _, _ = await self.change_status(first.id, "completed")
        self.assertEqual(status, 200)
        for suffix, expected in (
            ("", [first.id, second.id]), ("?status=pending", [second.id]),
            ("?status=completed", [first.id]), ("?status=returned", []),
        ):
            status, body, _ = await request("GET", "/api/orders/" + suffix, authorization=self.authorization)
            self.assertEqual(status, 200)
            self.assertCountEqual([row["id"] for row in json.loads(body)], expected)
        status, body, _ = await request("GET", f"/api/orders/{first.id}", authorization=self.authorization)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["status"], "completed")

    async def test_invalid_orders_and_client_controlled_prices_are_rejected(self) -> None:
        invalid: list[dict[str, object]] = [
            self.create_body(name=" "), self.create_body(email="not-an-email"),
            self.create_body(province=""), self.create_body(products=[]),
            self.create_body(status="completed"), self.create_body(id=100),
        ]
        for quantity in (0, -1, 1.5, True, "2"):
            invalid.append(self.create_body(products=[{"product_id": 1, "quantity": quantity}]))
        invalid.append(self.create_body(products=[{"product_id": 1, "quantity": 1, "price": "0.01"}]))
        invalid.append(self.create_body(products=[{"product_id": 2**64, "quantity": 1}]))
        for payload in invalid:
            with self.subTest(payload=payload):
                status, _, _ = await request("POST", "/api/orders/", payload)
                self.assertEqual(status, 422)
        self.assertEqual(await self.stock(1), 10)
        status, body, _ = await request("GET", "/api/orders/", authorization=self.authorization)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), [])

    async def test_unknown_product_does_not_create_a_partial_order(self) -> None:
        status, _, _ = await request("POST", "/api/orders/", self.create_body(products=[
            {"product_id": 1, "quantity": 1}, {"product_id": 999, "quantity": 1},
        ]))
        self.assertEqual(status, 404)
        self.assertEqual(await self.stock(1), 10)

    async def test_insufficient_stock_rolls_back_the_entire_order(self) -> None:
        status, _, _ = await request("POST", "/api/orders/", self.create_body(products=[
            {"product_id": 1, "quantity": 1}, {"product_id": 2, "quantity": 6},
        ]))
        self.assertEqual(status, 409)
        self.assertEqual(await self.stock(1), 10)
        self.assertEqual(await self.stock(2), 5)
        _, body, _ = await request("GET", "/api/orders/", authorization=self.authorization)
        self.assertEqual(json.loads(body), [])

    async def test_duplicate_product_lines_are_combined(self) -> None:
        order = await self.create(products=[
            {"product_id": 1, "quantity": 2}, {"product_id": 1, "quantity": 3},
        ])
        self.assertEqual(len(order.products), 1)
        self.assertEqual(order.products[0].quantity, 5)
        self.assertEqual(await self.stock(1), 5)

    async def test_duplicate_lines_cannot_bypass_the_stock_check(self) -> None:
        status, _, _ = await request("POST", "/api/orders/", self.create_body(products=[
            {"product_id": 1, "quantity": 6}, {"product_id": 1, "quantity": 6},
        ]))
        self.assertEqual(status, 409)
        self.assertEqual(await self.stock(1), 10)

    async def test_completed_then_returned_restores_stock_only_once(self) -> None:
        order = await self.create()
        for value, expected_stock in (("completed", 8), ("completed", 8), ("returned", 10), ("returned", 10)):
            status, body, _ = await self.change_status(order.id, value)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["status"], value)
            self.assertEqual(await self.stock(1), expected_stock)

    async def test_cancelled_restores_stock_only_once(self) -> None:
        order = await self.create()
        for _ in range(2):
            status, _, _ = await self.change_status(order.id, "cancelled")
            self.assertEqual(status, 200)
            self.assertEqual(await self.stock(1), 10)
        status, _, _ = await self.change_status(order.id, "completed")
        self.assertEqual(status, 409)

    async def test_invalid_status_changes_and_fields_are_rejected(self) -> None:
        order = await self.create()
        status, _, _ = await self.change_status(order.id, "returned")
        self.assertEqual(status, 409)
        status, _, _ = await self.change_status(order.id, "shipped")
        self.assertEqual(status, 422)
        status, _, _ = await request("PATCH", f"/api/orders/{order.id}/status",
                                   {"status": "completed", "email": "changed@example.com"}, self.authorization)
        self.assertEqual(status, 422)
        await self.change_status(order.id, "completed")
        for value in ("pending", "cancelled"):
            status, _, _ = await self.change_status(order.id, value)
            self.assertEqual(status, 409)
        self.assertEqual(await self.stock(1), 8)

    async def test_unknown_order_and_invalid_status_filter(self) -> None:
        status, _, _ = await request("GET", "/api/orders/999", authorization=self.authorization)
        self.assertEqual(status, 404)
        status, _, _ = await self.change_status(999, "completed")
        self.assertEqual(status, 404)
        status, _, _ = await request("GET", "/api/orders/?status=shipped", authorization=self.authorization)
        self.assertEqual(status, 422)
        status, _, _ = await request("GET", f"/api/orders/{2**64}", authorization=self.authorization)
        self.assertEqual(status, 422)

    async def test_order_snapshot_survives_product_changes_and_deletion(self) -> None:
        order = await self.create()
        product = ProductRepository(self.database).get_product(1)
        self.assertIsNotNone(product)
        if product is not None:
            product.name = "Nieuwe naam"
            product.price = Decimal("99.99")
            ProductRepository(self.database).update_product(product)
        status, _, _ = await request("DELETE", "/api/products/1", authorization=self.authorization)
        self.assertEqual(status, 204)
        status, body, _ = await request("GET", f"/api/orders/{order.id}", authorization=self.authorization)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["products"][0]["name"], "Ndebele mand")
        self.assertEqual(json.loads(body)["products"][0]["price"], "49.99")
        status, _, _ = await self.change_status(order.id, "cancelled")
        self.assertEqual(status, 200)
        status, _, _ = await request("GET", "/api/products/1")
        self.assertEqual(status, 404)

    async def test_orders_and_stock_survive_database_reopening(self) -> None:
        order = await self.create()
        reopened = Database(self.shop_path)
        restored = OrderService(OrderRepository(reopened)).get_order(order.id)
        self.assertEqual(restored, order)
        product = ProductRepository(reopened).get_product(1)
        self.assertIsNotNone(product)
        if product is not None:
            self.assertEqual(product.stock, 8)
        for product_id in (1, 2, 3):
            ProductRepository(reopened).delete_product(product_id)
        self.assertEqual(ProductRepository(Database(self.shop_path)).get_products(), [])

    def test_concurrent_orders_cannot_oversell(self) -> None:
        barrier = Barrier(2)
        create = OrderCreateRequest.model_validate(self.create_body(products=[{"product_id": 3, "quantity": 3}]))

        def place_order(_index: int) -> bool:
            barrier.wait(timeout=5)
            try:
                OrderService(OrderRepository(self.database)).create_order(create)
                return True
            except InsufficientStock:
                return False

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(place_order, range(2)))
        self.assertCountEqual(results, [True, False])
        self.assertEqual(len(OrderRepository(self.database).get_orders()), 1)
        product = ProductRepository(self.database).get_product(3)
        self.assertIsNotNone(product)
        if product is not None:
            self.assertEqual(product.stock, 0)

    def test_concurrent_cancellations_do_not_double_restock(self) -> None:
        service = OrderService(OrderRepository(self.database))
        order = service.create_order(OrderCreateRequest.model_validate(self.create_body()))
        barrier = Barrier(2)

        def cancel(_index: int) -> OrderStatus:
            barrier.wait(timeout=5)
            return service.update_status(order.id, OrderStatusUpdateRequest(status=OrderStatus.CANCELLED)).status

        with ThreadPoolExecutor(max_workers=2) as executor:
            self.assertEqual(list(executor.map(cancel, range(2))), [OrderStatus.CANCELLED] * 2)
        product = ProductRepository(self.database).get_product(1)
        self.assertIsNotNone(product)
        if product is not None:
            self.assertEqual(product.stock, 10)

    def set_made_to_order(self, product_id: int, enabled: bool, stock: int = 0) -> None:
        repository = ProductRepository(self.database)
        product = repository.get_product(product_id)
        assert product is not None
        product.isMadeToOrder = enabled
        product.stock = 0 if enabled else stock
        repository.update_product(product)

    async def test_mixed_order_deducts_only_stocked_products_and_cancel_restores_them(self) -> None:
        self.set_made_to_order(2, True)
        order = await self.create(products=[
            {"product_id": 1, "quantity": 2}, {"product_id": 2, "quantity": 100},
        ])
        self.assertEqual(await self.stock(1), 8)
        status, body, _ = await request("GET", "/api/products/2")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["stock"], 0)
        self.assertIs(json.loads(body)["isMadeToOrder"], True)
        for _ in range(2):
            status, body, _ = await self.change_status(order.id, "cancelled")
            self.assertEqual(status, 200, body)
        self.assertEqual(await self.stock(1), 10)
        with self.database.connect() as connection:
            self.assertEqual(connection.execute(
                "SELECT stock FROM products WHERE id = 2"
            ).fetchone()[0], 0)
            self.assertEqual(connection.execute(
                "SELECT stock_deducted FROM order_items WHERE order_id = ? AND product_id = 2",
                (order.id,),
            ).fetchone()[0], 0)

    async def test_returning_made_to_order_item_never_adds_inventory_after_mode_change(self) -> None:
        self.set_made_to_order(1, True)
        order = await self.create()
        self.set_made_to_order(1, False, stock=7)
        for state in ("completed", "returned", "returned"):
            status, body, _ = await self.change_status(order.id, state)
            self.assertEqual(status, 200, body)
        self.assertEqual(await self.stock(1), 7)

    async def test_cancelling_stocked_order_after_switch_to_made_to_order_keeps_no_stock(self) -> None:
        order = await self.create()
        self.set_made_to_order(1, True)
        status, body, _ = await self.change_status(order.id, "cancelled")
        self.assertEqual(status, 200, body)
        product = ProductRepository(self.database).get_product(1)
        assert product is not None
        self.assertEqual(product.stock, 0)
        with self.database.connect() as connection:
            self.assertEqual(connection.execute(
                "SELECT stock FROM products WHERE id = 1"
            ).fetchone()[0], 0)

    async def test_mixed_order_with_insufficient_regular_stock_rolls_back(self) -> None:
        self.set_made_to_order(1, True)
        status, body, _ = await request("POST", "/api/orders/", self.create_body(products=[
            {"product_id": 1, "quantity": 100}, {"product_id": 2, "quantity": 6},
        ]))
        self.assertEqual(status, 409, body)
        self.assertEqual(await self.stock(2), 5)
        self.assertEqual(OrderRepository(self.database).get_orders(), [])

    async def test_aggregated_made_to_order_quantity_cannot_overflow_sqlite(self) -> None:
        self.set_made_to_order(1, True)
        status, body, _ = await request("POST", "/api/orders/", self.create_body(products=[
            {"product_id": 1, "quantity": 2**63 - 1},
            {"product_id": 1, "quantity": 1},
        ]))
        self.assertEqual(status, 422, body)
        self.assertEqual(OrderRepository(self.database).get_orders(), [])

    async def test_legacy_order_items_still_restock_after_schema_upgrade(self) -> None:
        order = await self.create()
        with self.database.connect() as connection:
            connection.execute("ALTER TABLE order_items DROP COLUMN stock_deducted")
        Database(self.shop_path)
        Database(self.shop_path)
        status, body, _ = await self.change_status(order.id, "cancelled")
        self.assertEqual(status, 200, body)
        self.assertEqual(await self.stock(1), 10)

    async def test_inactive_products_cannot_be_ordered_even_when_made_to_order(self) -> None:
        repository = ProductRepository(self.database)
        product = repository.get_product(2)
        assert product is not None
        for made_to_order in (False, True):
            product.isActive = False
            product.isMadeToOrder = made_to_order
            repository.update_product(product)
            status, body, _ = await request("POST", "/api/orders/", self.create_body(products=[
                {"product_id": 1, "quantity": 2}, {"product_id": 2, "quantity": 1},
            ]))
            self.assertEqual(status, 404, body)
            self.assertEqual(await self.stock(1), 10)
            self.assertEqual(OrderRepository(self.database).get_orders(), [])

    async def test_deactivation_preserves_order_history_and_allows_cancellation(self) -> None:
        order = await self.create()
        repository = ProductRepository(self.database)
        product = repository.get_product(1)
        assert product is not None
        product.isActive = False
        repository.update_product(product)
        status, body, _ = await request(
            "GET", f"/api/orders/{order.id}", authorization=self.authorization
        )
        self.assertEqual(status, 200)
        self.assertEqual(OrderResponse.model_validate_json(body).products, order.products)
        status, body, _ = await self.change_status(order.id, "cancelled")
        self.assertEqual(status, 200, body)
        stored = repository.get_product(1, include_inactive=True)
        assert stored is not None
        self.assertEqual(stored.stock, 10)
        self.assertIs(stored.isActive, False)

    async def test_storage_errors_return_503_without_database_details(self) -> None:
        self.shop_path.write_bytes(b"invalid database")
        status, body, _ = await request("POST", "/api/orders/", self.create_body())
        self.assertEqual(status, 503)
        self.assertEqual(json.loads(body), {"detail": "Opslag tijdelijk niet beschikbaar"})


if __name__ == "__main__":
    unittest.main()
