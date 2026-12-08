from functools import lru_cache
from typing import Annotated

from fastapi import Depends

from app.repository.ProductRepository import ProductRepository
from app.service.ProductService import ProductService


@lru_cache(maxsize=1)
def get_product_repository() -> ProductRepository:
    return ProductRepository()


ProductRepositoryDep = Annotated[ProductRepository, Depends(get_product_repository)]


def get_product_service(repository: ProductRepositoryDep) -> ProductService:
    return ProductService(repository)


ProductServiceDep = Annotated[ProductService, Depends(get_product_service)]
