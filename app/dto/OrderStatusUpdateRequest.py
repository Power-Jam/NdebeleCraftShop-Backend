from pydantic import BaseModel, ConfigDict

from app.domain.enum.OrderStatusEnum import OrderStatus


class OrderStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: OrderStatus
