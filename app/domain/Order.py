from dataclasses import dataclass, field

from app.domain.Product import Product


@dataclass
class Order:
    id: int
    name: str
    email: str
    province: str
    status: str = "pending"
    products: list[Product] = field(default_factory=list[Product])
