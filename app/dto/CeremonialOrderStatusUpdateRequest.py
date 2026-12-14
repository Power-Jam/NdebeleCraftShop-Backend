from pydantic import BaseModel, ConfigDict

from app.domain.enum.CeremonialOrderStatusEnum import CeremonialOrderStatus


class CeremonialOrderStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: CeremonialOrderStatus
