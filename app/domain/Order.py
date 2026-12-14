from dataclasses import dataclass, field
from datetime import datetime

from app.domain.OrderItem import OrderItem
from app.domain.enum.OrderStatusEnum import OrderStatus


@dataclass
class Order:
    id: int
    name: str
    email: str
    province: str
    status: OrderStatus = OrderStatus.PENDING
    products: list[OrderItem] = field(default_factory=list[OrderItem])
    created_at: datetime | None = None
    address_line1: str = ""
    address_line2: str = ""
    suburb: str = ""
    city: str = ""
    postal_code: str = ""
    country: str = "ZA"
