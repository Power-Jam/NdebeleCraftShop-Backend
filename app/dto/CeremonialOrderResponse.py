from pydantic import AwareDatetime, BaseModel, ConfigDict

from app.domain.enum.CeremonialOrderStatusEnum import CeremonialOrderStatus


class CeremonialOrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    reason: str
    product_id: int
    product_name: str
    quantity: int
    created_at: AwareDatetime
    status: CeremonialOrderStatus
