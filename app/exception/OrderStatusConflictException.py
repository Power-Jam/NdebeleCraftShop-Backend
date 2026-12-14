from app.domain.enum.OrderStatusEnum import OrderStatus


class OrderStatusConflict(Exception):
    def __init__(self, order_id: int, current: OrderStatus, requested: OrderStatus) -> None:
        super().__init__(
            f"Bestelling {order_id} kan niet van {current.value} naar {requested.value}"
        )
