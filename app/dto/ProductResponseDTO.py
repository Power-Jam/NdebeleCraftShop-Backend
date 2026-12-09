from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class ProductResponseDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    price: Decimal
    image: str
    stock: int
    reorderThreshold: int
    category: str
