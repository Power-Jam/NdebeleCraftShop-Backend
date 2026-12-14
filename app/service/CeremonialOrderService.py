from app.domain.enum.CeremonialOrderStatusEnum import CeremonialOrderStatus
from app.dto.CeremonialOrderCreateRequest import CeremonialOrderCreateRequest
from app.dto.CeremonialOrderResponse import CeremonialOrderResponse
from app.dto.CeremonialOrderStatusUpdateRequest import CeremonialOrderStatusUpdateRequest
from app.repository.CeremonialOrderRepository import CeremonialOrderRepository


class CeremonialOrderService:
    def __init__(self, repository: CeremonialOrderRepository) -> None:
        self._repository = repository

    def create_order(self, create: CeremonialOrderCreateRequest) -> CeremonialOrderResponse:
        order = self._repository.create_order(
            create.name, create.email, create.reason, create.product_id, create.quantity
        )
        return CeremonialOrderResponse.model_validate(order)

    def get_orders(
        self, status: CeremonialOrderStatus | None = None
    ) -> list[CeremonialOrderResponse]:
        return [
            CeremonialOrderResponse.model_validate(order)
            for order in self._repository.get_orders(status)
        ]

    def get_order(self, order_id: int) -> CeremonialOrderResponse:
        return CeremonialOrderResponse.model_validate(self._repository.get_order(order_id))

    def delete_order(self, order_id: int) -> None:
        self._repository.delete_order(order_id)

    def update_status(
        self, order_id: int, update: CeremonialOrderStatusUpdateRequest
    ) -> CeremonialOrderResponse:
        return CeremonialOrderResponse.model_validate(
            self._repository.update_status(order_id, update.status)
        )
