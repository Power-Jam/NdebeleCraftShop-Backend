from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Query, Response, status

from app.dependencies import CeremonialOrderServiceDep, OrderMailServiceDep, get_current_admin
from app.domain.enum.CeremonialOrderStatusEnum import CeremonialOrderStatus
from app.dto.CeremonialOrderCreateRequest import CeremonialOrderCreateRequest
from app.dto.CeremonialOrderResponse import CeremonialOrderResponse
from app.dto.CeremonialOrderStatusUpdateRequest import CeremonialOrderStatusUpdateRequest

router = APIRouter(prefix="/ceremonial-orders", tags=["Ceremonial orders"])
CeremonialOrderId = Annotated[int, Path(gt=0, le=2**63 - 1)]


@router.post(
    "/", response_model=CeremonialOrderResponse, status_code=status.HTTP_201_CREATED
)
def create_order(
    create: CeremonialOrderCreateRequest, service: CeremonialOrderServiceDep,
    background_tasks: BackgroundTasks, mail: OrderMailServiceDep,
) -> CeremonialOrderResponse:
    order = service.create_order(create)
    background_tasks.add_task(mail.ceremonial_confirmation, order)
    return order


@router.get(
    "/",
    response_model=list[CeremonialOrderResponse],
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(get_current_admin)],
)
def get_orders(
    service: CeremonialOrderServiceDep,
    order_status: Annotated[CeremonialOrderStatus | None, Query(alias="status")] = None,
) -> list[CeremonialOrderResponse]:
    return service.get_orders(order_status)


@router.get(
    "/{order_id}",
    response_model=CeremonialOrderResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(get_current_admin)],
)
def get_order(
    order_id: CeremonialOrderId, service: CeremonialOrderServiceDep
) -> CeremonialOrderResponse:
    return service.get_order(order_id)


@router.patch(
    "/{order_id}/status",
    response_model=CeremonialOrderResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(get_current_admin)],
)
def update_status(
    order_id: CeremonialOrderId,
    update: CeremonialOrderStatusUpdateRequest,
    service: CeremonialOrderServiceDep,
) -> CeremonialOrderResponse:
    return service.update_status(order_id, update)


@router.delete(
    "/{order_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(get_current_admin)],
)
def delete_order(order_id: CeremonialOrderId, service: CeremonialOrderServiceDep) -> Response:
    service.delete_order(order_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
