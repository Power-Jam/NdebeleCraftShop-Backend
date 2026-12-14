import logging
from collections.abc import Mapping
from datetime import UTC, datetime
from decimal import Decimal

from app.domain.enum.OrderStatusEnum import OrderStatus
from app.dto.CeremonialOrderResponse import CeremonialOrderResponse
from app.dto.OrderResponse import OrderResponse
from app.mail.MailService import send_mail

logger = logging.getLogger(__name__)

STATUS_MESSAGES: dict[OrderStatus, str] = {
    OrderStatus.PENDING: "Your order is awaiting processing.",
    OrderStatus.COMPLETED: "Your order has been marked as completed. Please contact us if you need help.",
    OrderStatus.CANCELLED: "Your order has been cancelled. Please contact us if you have any questions.",
    OrderStatus.RETURNED: "Your order has been marked as returned. Please contact us to discuss the next steps.",
}


def _date(value: datetime | None) -> str:
    return value.astimezone(UTC).strftime("%d %B %Y, %H:%M UTC") if value else "Not recorded"


def _money(value: Decimal) -> str:
    return f"R {value:,.2f}"


class OrderMailService:
    def _send(
        self, recipient: str, subject: str, template_name: str,
        context: Mapping[str, object], reference: int,
    ) -> None:
        try:
            send_mail(recipient, subject, template_name, context)
        except Exception as exc:
            # The order is already committed. A mail failure must not invite a duplicate order.
            logger.error(
                "Email delivery failed: template=%s reference=%s error=%s",
                template_name, reference, type(exc).__name__,
            )

    def order_confirmation(self, order: OrderResponse) -> None:
        subtotal = sum((item.price * item.quantity for item in order.products), Decimal("0"))
        address = [
            order.address_line1, order.address_line2, order.suburb, order.city,
            order.province, order.postal_code, "South Africa",
        ]
        self._send(
            order.email, f"Order #{order.id} received", "order_confirmation.html",
            {
                "customer_name": order.name, "order_id": order.id,
                "order_date": _date(order.created_at),
                "order_items": [
                    {"name": item.name, "quantity": item.quantity,
                     "line_total": _money(item.price * item.quantity)}
                    for item in order.products
                ],
                "subtotal": _money(subtotal), "shipping_total": "To be confirmed",
                "total": "To be confirmed",
                "shipping_address_lines": [line for line in address if line],
            },
            order.id,
        )

    def order_status_update(self, order: OrderResponse, previous: OrderStatus) -> None:
        self._send(
            order.email, f"Order #{order.id}: {order.status.value.title()}", "order_status_update.html",
            {
                "customer_name": order.name, "order_id": order.id,
                "order_date": _date(order.created_at),
                "previous_status": previous.value.title(),
                "new_status": order.status.value.title(),
                "status_message": STATUS_MESSAGES[order.status],
                "order_url": None,
            },
            order.id,
        )

    def ceremonial_confirmation(self, order: CeremonialOrderResponse) -> None:
        self._send(
            order.email, f"Ceremonial request #{order.id} received", "ceremonial_order_confirmation.html",
            {
                "customer_name": order.name, "request_id": order.id,
                "product_name": order.product_name, "quantity": order.quantity,
                "reason": order.reason, "request_date": _date(order.created_at),
            },
            order.id,
        )
