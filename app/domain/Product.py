from dataclasses import dataclass
from decimal import Decimal


@dataclass
class Product:
    id: int
    name: str
    price: Decimal
    image: str
    stock: int
    reorderThreshold: int
    category: str
