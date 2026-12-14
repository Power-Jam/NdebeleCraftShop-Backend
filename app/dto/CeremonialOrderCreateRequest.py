from pydantic import BaseModel, ConfigDict, Field


class CeremonialOrderCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=200)
    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    reason: str = Field(min_length=1, max_length=4000)
    product_id: int = Field(gt=0, le=2**63 - 1, strict=True)
    quantity: int = Field(gt=0, le=2**63 - 1, strict=True)
