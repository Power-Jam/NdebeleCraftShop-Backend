from collections.abc import Callable

from app.domain.enum.OrderStatusEnum import OrderStatus
from app.dto.OrderCreateRequest import OrderCreateRequest
from app.dto.OrderResponse import OrderResponse
from app.dto.OrderStatusUpdateRequest import OrderStatusUpdateRequest
from app.exception.OrderStatusConflictException import OrderStatusConflict
from app.repository.OrderRepository import OrderRepository

ALLOWED_TRANSITIONS: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.PENDING: frozenset({OrderStatus.COMPLETED, OrderStatus.CANCELLED}),
    OrderStatus.COMPLETED: frozenset({OrderStatus.RETURNED}),
    OrderStatus.RETURNED: frozenset(),
    OrderStatus.CANCELLED: frozenset(),
}


class OrderService:
    def __init__(self, repository: OrderRepository) -> None:
        self._repository = repository

    def create_order(self, create: OrderCreateRequest) -> OrderResponse:
        quantities: dict[int, int] = {}
        for item in create.products:
            quantities[item.product_id] = quantities.get(item.product_id, 0) + item.quantity
        order = self._repository.create_order(
            create.name,
            create.email,
            create.province,
            quantities,
            address_line1=create.address_line1,
            address_line2=create.address_line2,
            suburb=create.suburb,
            city=create.city,
            postal_code=create.postal_code,
            country=create.country,
        )
        return OrderResponse.model_validate(order)

    def get_orders(self, status: OrderStatus | None = None) -> list[OrderResponse]:
        return [
            OrderResponse.model_validate(order)
            for order in self._repository.get_orders(status)
        ]

    def get_order(self, order_id: int) -> OrderResponse:
        return OrderResponse.model_validate(self._repository.get_order(order_id))

    def update_status(
        self, order_id: int, update: OrderStatusUpdateRequest, *,
        on_change: Callable[[OrderResponse, OrderStatus], None] | None = None,
    ) -> OrderResponse:
        order = self._repository.get_order(order_id)
        if (
            update.status != order.status
            and update.status not in ALLOWED_TRANSITIONS[order.status]
        ):
            raise OrderStatusConflict(order_id, order.status, update.status)
        updated, changed = self._repository.update_status(order_id, order.status, update.status)
        response = OrderResponse.model_validate(updated)
        if changed and on_change is not None:
            on_change(response, order.status)
        return response
