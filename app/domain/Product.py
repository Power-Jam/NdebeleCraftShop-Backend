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
    maker: str
    description: str
    isCeremonialItem: bool = False
    isMadeToOrder: bool = False
    isActive: bool = True
    unitCost: Decimal = Decimal("0")
