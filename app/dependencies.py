from typing import Annotated

from fastapi import Depends

from app.service.ProductService import ProductService

ProductServiceDep = Annotated[ProductService, Depends(ProductService)]
