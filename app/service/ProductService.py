from app.domain.Product import Product
from app.dto.ProductResponseDTO import ProductResponseDTO
from app.dto.ProductUpdateDTO import ProductUpdateDTO
from app.exception.ProductNotFound import ProductNotFound
from app.repository.ProductRepository import ProductRepository


class ProductService:
    def __init__(self, repository: ProductRepository) -> None:
        self._repository = repository

    def get_products(self) -> list[ProductResponseDTO]:
        return [
            ProductResponseDTO.model_validate(product)
            for product in self._repository.get_products()
        ]

    def get_products_by_category(self, category: str) -> list[ProductResponseDTO]:
        normalized_category = category.strip().casefold()
        return [
            ProductResponseDTO.model_validate(product)
            for product in self._repository.get_products()
            if product.category.casefold() == normalized_category
        ]

    def search_products(self, query: str) -> list[ProductResponseDTO]:
        search_term = query.strip().casefold()
        if not search_term:
            return []

        return [
            ProductResponseDTO.model_validate(product)
            for product in self._repository.get_products()
            if search_term in product.name.casefold()
        ]

    def get_product(self, product_id: int) -> ProductResponseDTO:
        product = self._repository.get_product(product_id)
        if product is None:
            raise ProductNotFound(product_id)
        return ProductResponseDTO.model_validate(product)

    def update_product(
        self, product_id: int, update: ProductUpdateDTO
    ) -> ProductResponseDTO:
        product = Product(
            id=product_id,
            name=update.name,
            price=update.price,
            image=update.image,
            stock=update.stock,
            reorderThreshold=update.reorderThreshold,
            category=update.category,
        )
        updated_product = self._repository.update_product(product)
        if updated_product is None:
            raise ProductNotFound(product_id)
        return ProductResponseDTO.model_validate(updated_product)

    def delete_product(self, product_id: int) -> None:
        if not self._repository.delete_product(product_id):
            raise ProductNotFound(product_id)
