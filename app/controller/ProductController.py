from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.dependencies import ProductServiceDep
from app.dto.ProductResponseDTO import ProductResponseDTO
from app.dto.ProductUpdateDTO import ProductUpdateDTO

router = APIRouter(prefix="/products", tags=["Products"])


@router.get(
    "/", response_model=list[ProductResponseDTO], status_code=status.HTTP_200_OK
)
def get_products(
    service: ProductServiceDep,
) -> list[ProductResponseDTO]:
    return service.get_products()


@router.get(
    "/category/{category}",
    response_model=list[ProductResponseDTO],
    status_code=status.HTTP_200_OK,
)
def get_products_by_category(
    category: str,
    service: ProductServiceDep,
) -> list[ProductResponseDTO]:
    return service.get_products_by_category(category)


@router.get(
    "/search", response_model=list[ProductResponseDTO], status_code=status.HTTP_200_OK
)
def search_products(
    q: Annotated[str, Query(min_length=1, pattern=r"\S")],
    service: ProductServiceDep,
) -> list[ProductResponseDTO]:
    return service.search_products(q)


@router.get(
    "/{product_id}", response_model=ProductResponseDTO, status_code=status.HTTP_200_OK
)
def get_product(
    product_id: int,
    service: ProductServiceDep,
) -> ProductResponseDTO:
    return service.get_product(product_id)


@router.put(
    "/{product_id}", response_model=ProductResponseDTO, status_code=status.HTTP_200_OK
)
def update_product(
    product_id: int,
    update: ProductUpdateDTO,
    service: ProductServiceDep,
) -> ProductResponseDTO:
    return service.update_product(product_id, update)


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(
    product_id: int,
    service: ProductServiceDep,
) -> Response:
    service.delete_product(product_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
