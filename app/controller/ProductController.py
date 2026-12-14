from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, UploadFile, status

from app.dependencies import ProductServiceDep, get_current_admin
from app.dto.ProductRequest import ProductRequest
from app.dto.ProductResponse import ProductResponse
from app.service.ProductService import MAX_IMAGE_BYTES

router = APIRouter(prefix="/products", tags=["Products"])
admin_router = APIRouter(
    prefix="/admin/products",
    tags=["Admin products"],
    dependencies=[Depends(get_current_admin)],
)
ProductId = Annotated[int, Path(gt=0, le=2**63 - 1)]


@admin_router.get(
    "/", response_model=list[ProductResponse], status_code=status.HTTP_200_OK
)
def get_admin_products(service: ProductServiceDep) -> list[ProductResponse]:
    return service.get_admin_products()


@admin_router.get(
    "/{product_id}", response_model=ProductResponse, status_code=status.HTTP_200_OK
)
def get_admin_product(product_id: ProductId, service: ProductServiceDep) -> ProductResponse:
    return service.get_admin_product(product_id)


@admin_router.get("/{product_id}/image", status_code=status.HTTP_200_OK)
def get_admin_product_image(product_id: ProductId, service: ProductServiceDep) -> Response:
    image = service.get_image(product_id, include_inactive=True)
    return Response(
        content=image.data,
        media_type=image.content_type,
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"},
    )


@router.post(
    "/",
    response_model=ProductResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(get_current_admin)],
)
def create_product(
    create: ProductRequest, service: ProductServiceDep
) -> ProductResponse:
    return service.create_product(create)


@router.get(
    "/", response_model=list[ProductResponse], status_code=status.HTTP_200_OK
)
def get_products(
    service: ProductServiceDep,
) -> list[ProductResponse]:
    return service.get_products()


@router.get("/categories", response_model=list[str], status_code=status.HTTP_200_OK)
def get_categories(service: ProductServiceDep) -> list[str]:
    return service.get_categories()


@router.get(
    "/category/{category}",
    response_model=list[ProductResponse],
    status_code=status.HTTP_200_OK,
)
def get_products_by_category(
    category: str,
    service: ProductServiceDep,
) -> list[ProductResponse]:
    return service.get_products_by_category(category)


@router.get(
    "/search", response_model=list[ProductResponse], status_code=status.HTTP_200_OK
)
def search_products(
    q: Annotated[str, Query(min_length=1, pattern=r"\S")],
    service: ProductServiceDep,
) -> list[ProductResponse]:
    return service.search_products(q)


@router.get(
    "/{product_id}", response_model=ProductResponse, status_code=status.HTTP_200_OK
)
def get_product(
    product_id: int,
    service: ProductServiceDep,
) -> ProductResponse:
    return service.get_product(product_id)


@router.put(
    "/{product_id}",
    response_model=ProductResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(get_current_admin)],
)
def update_product(
    product_id: int,
    update: ProductRequest,
    service: ProductServiceDep,
) -> ProductResponse:
    return service.update_product(product_id, update)


@router.delete(
    "/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(get_current_admin)],
)
def delete_product(
    product_id: int,
    service: ProductServiceDep,
) -> Response:
    service.delete_product(product_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put(
    "/{product_id}/image",
    response_model=ProductResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(get_current_admin)],
)
def upload_product_image(
    product_id: ProductId, file: UploadFile, service: ProductServiceDep
) -> ProductResponse:
    data = file.file.read(MAX_IMAGE_BYTES + 1)
    return service.upload_image(product_id, data)


@router.get("/{product_id}/image", status_code=status.HTTP_200_OK)
def get_product_image(product_id: ProductId, service: ProductServiceDep) -> Response:
    image = service.get_image(product_id)
    return Response(
        content=image.data,
        media_type=image.content_type,
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache"},
    )
