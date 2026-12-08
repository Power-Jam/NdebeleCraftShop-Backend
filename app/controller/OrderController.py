from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.service import OrderService

router = APIRouter(prefix="/orders", tags=["Orders"])


@router.get("/")
def get_orders(
    service: Annotated[OrderService, Depends(OrderService)],
):
    return service.get_orders()


@router.get("/{order_id}")
def get_order(
    order_id: int,
    service: Annotated[OrderService, Depends(OrderService)],
):
    order = service.get_order(order_id)

    if order is None:
        raise HTTPException(status_code=404, detail="Order niet gevonden")

    return order