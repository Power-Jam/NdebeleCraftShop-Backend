from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Query, status

from app.dependencies import OrderMailServiceDep, OrderServiceDep, get_current_admin
from app.domain.enum.OrderStatusEnum import OrderStatus
from app.dto.OrderCreateRequest import OrderCreateRequest
from app.dto.OrderResponse import OrderResponse
from app.dto.OrderStatusUpdateRequest import OrderStatusUpdateRequest

router = APIRouter(prefix="/orders", tags=["Orders"])
OrderId = Annotated[int, Path(gt=0, le=2**63 - 1)]


@router.post("/", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def create_order(
    create: OrderCreateRequest, service: OrderServiceDep,
    background_tasks: BackgroundTasks, mail: OrderMailServiceDep,
) -> OrderResponse:
    order = service.create_order(create)
    background_tasks.add_task(mail.order_confirmation, order)
    return order


@router.get(
    "/",
    response_model=list[OrderResponse],
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(get_current_admin)],
)
def get_orders(
    service: OrderServiceDep,
    order_status: Annotated[OrderStatus | None, Query(alias="status")] = None,
) -> list[OrderResponse]:
    return service.get_orders(order_status)


@router.get(
    "/{order_id}",
    response_model=OrderResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(get_current_admin)],
)
def get_order(
    order_id: OrderId, service: OrderServiceDep
) -> OrderResponse:
    return service.get_order(order_id)


@router.patch(
    "/{order_id}/status",
    response_model=OrderResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(get_current_admin)],
)
def update_status(
    order_id: OrderId,
    update: OrderStatusUpdateRequest,
    service: OrderServiceDep,
    background_tasks: BackgroundTasks,
    mail: OrderMailServiceDep,
) -> OrderResponse:
    def notify(updated: OrderResponse, previous: OrderStatus) -> None:
        background_tasks.add_task(mail.order_status_update, updated, previous)

    return service.update_status(order_id, update, on_change=notify)
