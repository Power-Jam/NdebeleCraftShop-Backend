from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class ProductUpdateDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1)
    price: Decimal = Field(ge=0)
    image: str
    stock: int = Field(ge=0)
    reorderThreshold: int = Field(ge=0)
    category: str = Field(min_length=1)
