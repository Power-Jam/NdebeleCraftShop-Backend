from typing import Annotated

from fastapi import APIRouter, Query

from app.dependencies import ProductServiceDep
from app.dto.ProductResponseDTO import ProductResponseDTO

router = APIRouter(prefix="/products", tags=["Products"])


@router.get("/", response_model=list[ProductResponseDTO])
def get_products(
    service: ProductServiceDep,
) -> list[ProductResponseDTO]:
    return service.get_products()


@router.get("/category/{category}", response_model=list[ProductResponseDTO])
def get_products_by_category(
    category: str,
    service: ProductServiceDep,
) -> list[ProductResponseDTO]:
    return service.get_products_by_category(category)


@router.get("/search", response_model=list[ProductResponseDTO])
def search_products(
    q: Annotated[str, Query(min_length=1, pattern=r"\S")],
    service: ProductServiceDep,
) -> list[ProductResponseDTO]:
    return service.search_products(q)
