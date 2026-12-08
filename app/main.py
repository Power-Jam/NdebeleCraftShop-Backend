from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse

from app.controller import (
    UserController,
    ProductController,
    OrderController,
)
from app.exception.ProductNotFound import ProductNotFound

app = FastAPI(
    docs_url=None,
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)


@app.exception_handler(ProductNotFound)
async def product_not_found_handler(
    _request: Request, exc: ProductNotFound
) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": str(exc)})


api_router = APIRouter(prefix="/api")
api_router.include_router(UserController.router)
api_router.include_router(ProductController.router)
api_router.include_router(OrderController.router)
app.include_router(api_router)
