from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.enum.SouthAfricanProvinceEnum import SouthAfricanProvince


class OrderItemCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: int = Field(gt=0, le=2**63 - 1, strict=True)
    quantity: int = Field(gt=0, le=2**63 - 1, strict=True)


class OrderCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=200)
    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    address_line1: str = Field(min_length=1, max_length=200)
    address_line2: str = Field(default="", max_length=200)
    suburb: str = Field(default="", max_length=100)
    city: str = Field(min_length=1, max_length=100)
    province: SouthAfricanProvince
    postal_code: str = Field(pattern=r"^[0-9]{4}$")
    country: Literal["ZA"] = "ZA"
    products: list[OrderItemCreateRequest] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_total_quantities(self) -> Self:
        quantities: dict[int, int] = {}
        for item in self.products:
            quantities[item.product_id] = quantities.get(item.product_id, 0) + item.quantity
            if quantities[item.product_id] > 2**63 - 1:
                raise ValueError("De totale hoeveelheid per product is te groot")
        return self
