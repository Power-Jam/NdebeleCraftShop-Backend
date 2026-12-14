import json
import unittest
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch

from app.database.Database import Database
from app.dependencies import get_database
from app.domain.enum.OrderStatusEnum import OrderStatus
from app.dto.OrderResponse import OrderResponse
from app.dto.OrderStatusUpdateRequest import OrderStatusUpdateRequest
from app.exception.MailDeliveryFailedException import MailDeliveryFailed
from app.mail.MailService import MailService
from app.mail.MailSettings import MailSettings
from app.mail.OrderMailService import OrderMailService
from app.main import app
from app.repository.OrderRepository import OrderRepository
from app.repository.ProductRepository import ProductRepository
from app.repository.UserRepository import UserRepository
from app.security.passwords import hash_password
from app.service.OrderService import OrderService
from tests.api_client import basic_authorization, request
from tests.fixtures import add_test_products


@dataclass
class SentMail:
    to: str
    subject: str
    template: str
    html: str
    context: Mapping[str, object]


class OrderMailTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.password_hash = hash_password("Mail-workflow-test-password")

    def setUp(self) -> None:
        self.directory = TemporaryDirectory()
        self.database = Database(Path(self.directory.name) / "database.db")
        add_test_products(self.database)
        self.products = ProductRepository(self.database)
        self.ceremonial = self.products.create_product(
            "Ceremonial sample", Decimal("100"), 2, 1, "Ceremonial",
            "Maker", "Description", isCeremonialItem=True,
        )
        UserRepository(self.database).create_admin("Admin", "admin@example.com", self.password_hash)
        self.authorization = basic_authorization("admin@example.com", "Mail-workflow-test-password")
        app.dependency_overrides[get_database] = lambda: self.database
        self.renderer = MailService(MailSettings.model_validate({
            "username": "shop@example.com", "password": "fake-password",
            "sender_email": "shop@example.com",
        }))
        self.sent: list[SentMail] = []
        self.patcher = patch("app.mail.OrderMailService.send_mail", side_effect=self.capture)
        self.sender = self.patcher.start()

    def tearDown(self) -> None:
        self.patcher.stop()
        del app.dependency_overrides[get_database]
        self.directory.cleanup()

    def capture(
        self, to: str, subject: str, template: str, context: Mapping[str, object]
    ) -> None:
        html = self.renderer.render_template(template, context)
        self.sent.append(SentMail(to, subject, template, html, context))

    @staticmethod
    def payload(**changes: object) -> dict[str, object]:
        body: dict[str, object] = {
            "name": "Customer", "email": "customer@example.com",
            "address_line1": "1 Sample Street", "city": "Pretoria",
            "province": "Gauteng", "postal_code": "0083",
            "products": [{"product_id": 1, "quantity": 2}],
        }
        body.update(changes)
        return body

    async def create(self, **changes: object) -> OrderResponse:
        status, body, _ = await request("POST", "/api/orders/", self.payload(**changes))
        self.assertEqual(status, 201, body)
        return OrderResponse.model_validate_json(body)

    async def test_order_confirmation_renders_snapshot_prices_address_and_escaped_customer(self) -> None:
        order = await self.create(name="<script>Customer</script>", products=[
            {"product_id": 1, "quantity": 2}, {"product_id": 2, "quantity": 1},
        ])
        self.assertEqual(len(self.sent), 1)
        mail = self.sent[0]
        self.assertEqual(mail.to, order.email)
        self.assertEqual(mail.template, "order_confirmation.html")
        self.assertIn(f"#{order.id}", mail.subject)
        self.assertIn("R 99.98", mail.html)
        self.assertIn("R 129.97", mail.html)
        self.assertIn("0083", mail.html)
        self.assertIn("South Africa", mail.html)
        self.assertIn("To be confirmed", mail.html)
        self.assertIn("not payment", mail.html)
        self.assertIn("&lt;script&gt;Customer&lt;/script&gt;", mail.html)
        self.assertNotIn("<script>", mail.html)
        self.assertNotIn('href="None"', mail.html)
        self.assertNotIn('src="None"', mail.html)
        self.assertNotIn("Handmade by", mail.html)
        self.assertEqual(OrderRepository(self.database).get_order(order.id).name, order.name)

    async def test_failed_order_creation_does_not_send_confirmation(self) -> None:
        for payload, expected in ((self.payload(products=[{"product_id": 1, "quantity": 999}]), 409), ({}, 422)):
            status, body, _ = await request("POST", "/api/orders/", payload)
            self.assertEqual(status, expected, body)
        self.assertEqual(self.sent, [])

    async def test_status_emails_only_for_real_successful_changes(self) -> None:
        order = await self.create()
        self.sent.clear()
        for value in ("completed", "completed", "returned", "returned"):
            status, body, _ = await request(
                "PATCH", f"/api/orders/{order.id}/status", {"status": value}, self.authorization
            )
            self.assertEqual(status, 200, body)
        self.assertEqual(len(self.sent), 2)
        self.assertEqual([mail.template for mail in self.sent], ["order_status_update.html"] * 2)
        self.assertEqual(self.sent[0].context["previous_status"], "Pending")
        self.assertEqual(self.sent[0].context["new_status"], "Completed")
        self.assertEqual(self.sent[1].context["previous_status"], "Completed")
        self.assertEqual(self.sent[1].context["new_status"], "Returned")
        self.assertNotIn("View your order", self.sent[0].html)
        status, _, _ = await request(
            "PATCH", f"/api/orders/{order.id}/status", {"status": "cancelled"}, self.authorization
        )
        self.assertEqual(status, 409)
        self.assertEqual(len(self.sent), 2)

    async def test_unauthorized_invalid_and_read_only_requests_do_not_send_mail(self) -> None:
        order = await self.create()
        self.sent.clear()
        status, _, _ = await request("GET", f"/api/orders/{order.id}", authorization=self.authorization)
        self.assertEqual(status, 200)
        status, _, _ = await request("PATCH", f"/api/orders/{order.id}/status", {"status": "completed"})
        self.assertEqual(status, 401)
        status, _, _ = await request(
            "PATCH", f"/api/orders/{order.id}/status", {"status": "invalid"}, self.authorization
        )
        self.assertEqual(status, 422)
        self.assertEqual(self.sent, [])

    async def test_ceremonial_receipt_renders_reason_and_manual_updates_send_no_extra_mail(self) -> None:
        status, body, _ = await request("POST", "/api/ceremonial-orders/", {
            "name": "Customer", "email": "customer@example.com",
            "reason": '<img src="invalid">For a ceremony',
            "product_id": self.ceremonial.id, "quantity": 7,
        })
        self.assertEqual(status, 201, body)
        self.assertEqual(len(self.sent), 1)
        mail = self.sent[0]
        self.assertEqual(mail.template, "ceremonial_order_confirmation.html")
        self.assertIn("Ceremonial sample", mail.html)
        self.assertIn("Quantity 7", mail.html)
        self.assertIn("&lt;img", mail.html)
        self.assertIn("not a payment confirmation", mail.html)
        self.assertEqual(self.products.get_product(self.ceremonial.id), self.ceremonial)
        order_id = json.loads(body)["id"]
        for state in ("contacted", "closed"):
            status, body, _ = await request(
                "PATCH", f"/api/ceremonial-orders/{order_id}/status", {"status": state}, self.authorization
            )
            self.assertEqual(status, 200, body)
        status, _, _ = await request(
            "DELETE", f"/api/ceremonial-orders/{order_id}", authorization=self.authorization
        )
        self.assertEqual(status, 204)
        self.assertEqual(len(self.sent), 1)

    async def test_smtp_failure_does_not_rollback_order_or_expose_recipient_in_logs(self) -> None:
        self.sender.side_effect = MailDeliveryFailed()
        with self.assertLogs("app.mail.OrderMailService", level="ERROR") as logged:
            order = await self.create()
        self.assertEqual(len(OrderRepository(self.database).get_orders()), 1)
        product = self.products.get_product(1)
        assert product is not None
        self.assertEqual(product.stock, 8)
        self.assertIn("MailDeliveryFailed", " ".join(logged.output))
        self.assertNotIn(order.email, " ".join(logged.output))

    async def test_failed_status_email_does_not_rollback_or_repeat_transition(self) -> None:
        order = await self.create()
        self.sender.reset_mock()
        self.sender.side_effect = MailDeliveryFailed()
        with self.assertLogs("app.mail.OrderMailService", level="ERROR"):
            status, body, _ = await request(
                "PATCH", f"/api/orders/{order.id}/status", {"status": "cancelled"}, self.authorization
            )
        self.assertEqual(status, 200, body)
        self.assertEqual(OrderRepository(self.database).get_order(order.id).status, OrderStatus.CANCELLED)
        status, _, _ = await request(
            "PATCH", f"/api/orders/{order.id}/status", {"status": "cancelled"}, self.authorization
        )
        self.assertEqual(status, 200)
        self.assertEqual(self.sender.call_count, 1)

    async def test_concurrent_identical_status_changes_send_one_email(self) -> None:
        order = await self.create()
        self.sent.clear()
        barrier = Barrier(2)
        service = OrderService(OrderRepository(self.database))

        def cancel(_index: int) -> OrderStatus:
            barrier.wait(timeout=5)
            return service.update_status(
                order.id, OrderStatusUpdateRequest(status=OrderStatus.CANCELLED),
                on_change=OrderMailService().order_status_update,
            ).status

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(cancel, range(2)))
        self.assertEqual(results, [OrderStatus.CANCELLED] * 2)
        self.assertEqual(len(self.sent), 1)

    async def test_branding_urls_render_only_when_configured(self) -> None:
        self.renderer = MailService(MailSettings.model_validate({
            "username": "shop@example.com", "password": "fake-password",
            "sender_email": "shop@example.com", "site_name": "Custom Shop",
            "site_url": "https://shop.example.com/",
            "brand_image_url": "https://shop.example.com/banner.jpg",
            "support_email": "support@example.com",
        }))
        await self.create()
        html = self.sent[0].html
        self.assertIn("Custom Shop", html)
        self.assertIn('href="https://shop.example.com/"', html)
        self.assertIn('src="https://shop.example.com/banner.jpg"', html)
        self.assertIn("mailto:support@example.com", html)

    async def test_legacy_order_without_date_renders_without_inventing_one(self) -> None:
        order = await self.create()
        self.sent.clear()
        OrderMailService().order_status_update(
            order.model_copy(update={"created_at": None, "status": OrderStatus.COMPLETED}),
            OrderStatus.PENDING,
        )
        self.assertEqual(len(self.sent), 1)
        self.assertIn("Not recorded", self.sent[0].html)
