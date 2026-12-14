from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class ProductRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1)
    price: Decimal = Field(ge=0)
    unitCost: Decimal = Field(ge=0)
    stock: int = Field(ge=0, le=2**63 - 1)
    reorderThreshold: int = Field(ge=0, le=2**63 - 1)
    category: str = Field(min_length=1)
    maker: str = Field(min_length=1)
    description: str = Field(min_length=1)
    isCeremonialItem: bool = Field(strict=True)
    isMadeToOrder: bool = Field(default=False, strict=True)
    isActive: bool = Field(default=True, strict=True)
