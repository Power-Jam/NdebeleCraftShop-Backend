from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class ProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    price: Decimal
    unitCost: Decimal
    image: str
    stock: int
    reorderThreshold: int
    category: str
    maker: str
    description: str
    isCeremonialItem: bool
    isMadeToOrder: bool
    isActive: bool
