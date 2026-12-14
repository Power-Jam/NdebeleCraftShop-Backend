from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_redoc_html
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse

from app.controller import (
    CeremonialOrderController,
    OrderController,
    ProductController,
    UserController,
)
from app.exception.CeremonialOrderNotFoundException import CeremonialOrderNotFound
from app.exception.CeremonialOrderRequiredException import CeremonialOrderRequired
from app.exception.CeremonialProductRequiredException import CeremonialProductRequired
from app.exception.InsufficientStockException import InsufficientStock
from app.exception.InvalidCredentialsException import InvalidCredentials
from app.exception.InvalidProductImageException import InvalidProductImage
from app.exception.OrderNotFoundException import OrderNotFound
from app.exception.OrderStatusConflictException import OrderStatusConflict
from app.exception.ProductImageNotFoundException import ProductImageNotFound
from app.exception.ProductImageTooLargeException import ProductImageTooLarge
from app.exception.ProductNotFoundException import ProductNotFound
from app.exception.StorageUnavailableException import StorageUnavailable

app = FastAPI(
    docs_url=None,
    redoc_url=None,
    openapi_url="/api/openapi.json",
)


@app.get("/api/favicon.svg", include_in_schema=False)
def favicon() -> FileResponse:
    return FileResponse(
        Path(__file__).resolve().parent / "static" / "favicon.svg",
        media_type="image/svg+xml",
    )


@app.get("/favicon.ico", include_in_schema=False)
def browser_favicon() -> RedirectResponse:
    return RedirectResponse(url="/api/favicon.svg")


@app.get("/api/redoc", include_in_schema=False)
def redoc() -> HTMLResponse:
    return get_redoc_html(
        openapi_url="/api/openapi.json",
        title=f"{app.title} - ReDoc",
        redoc_favicon_url="/api/favicon.svg",
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=False,
)


@app.exception_handler(ProductNotFound)
@app.exception_handler(OrderNotFound)
@app.exception_handler(ProductImageNotFound)
@app.exception_handler(CeremonialOrderNotFound)
async def not_found_handler(
    _request: Request,
    exc: ProductNotFound | OrderNotFound | ProductImageNotFound | CeremonialOrderNotFound,
) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(InvalidProductImage)
async def invalid_product_image_handler(
    _request: Request, exc: InvalidProductImage
) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": str(exc)})


@app.exception_handler(ProductImageTooLarge)
async def product_image_too_large_handler(
    _request: Request, exc: ProductImageTooLarge
) -> JSONResponse:
    return JSONResponse(status_code=413, content={"detail": str(exc)})


@app.exception_handler(InsufficientStock)
@app.exception_handler(OrderStatusConflict)
@app.exception_handler(CeremonialOrderRequired)
@app.exception_handler(CeremonialProductRequired)
async def order_conflict_handler(
    _request: Request,
    exc: (
        InsufficientStock | OrderStatusConflict | CeremonialOrderRequired
        | CeremonialProductRequired
    ),
) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.exception_handler(StorageUnavailable)
async def storage_unavailable_handler(
    _request: Request, _exc: StorageUnavailable
) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": "Opslag tijdelijk niet beschikbaar"})


@app.exception_handler(InvalidCredentials)
async def invalid_credentials_handler(
    _request: Request, _exc: InvalidCredentials
) -> JSONResponse:
    return JSONResponse(
        status_code=401,
        content={"detail": "Invalid username or password"},
        headers={"WWW-Authenticate": 'Basic realm="admin"', "Cache-Control": "no-store"},
    )


api_router = APIRouter(prefix="/api")
api_router.include_router(UserController.router)
api_router.include_router(ProductController.router)
api_router.include_router(ProductController.admin_router)
api_router.include_router(OrderController.router)
api_router.include_router(CeremonialOrderController.router)
app.include_router(api_router)
