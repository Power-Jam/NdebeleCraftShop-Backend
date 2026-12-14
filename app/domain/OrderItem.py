from dataclasses import dataclass
from decimal import Decimal


@dataclass
class OrderItem:
    product_id: int
    name: str
    price: Decimal
    quantity: int
