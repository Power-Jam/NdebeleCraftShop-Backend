from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict

from app.domain.enum.OrderStatusEnum import OrderStatus


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    product_id: int
    name: str
    price: Decimal
    quantity: int


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    province: str
    address_line1: str
    address_line2: str
    suburb: str
    city: str
    postal_code: str
    country: Literal["ZA"]
    created_at: AwareDatetime | None
    status: OrderStatus
    products: list[OrderItemResponse]
