from dataclasses import dataclass
from datetime import datetime

from app.domain.enum.CeremonialOrderStatusEnum import CeremonialOrderStatus


@dataclass
class CeremonialOrder:
    id: int
    name: str
    email: str
    reason: str
    product_id: int
    product_name: str
    quantity: int
    created_at: datetime
    status: CeremonialOrderStatus = CeremonialOrderStatus.PENDING
