from decimal import Decimal

from app.domain.Product import Product
from app.dto.ProductResponseDTO import ProductResponseDTO


class ProductService:
    def get_products(self) -> list[ProductResponseDTO]:
        return [
            ProductResponseDTO.model_validate(product)
            for product in self._get_products()
        ]

    def _get_products(self) -> list[Product]:
        # Temporary example data; replace this with a repository call later.
        return [
            Product(
                id=1,
                name="Ndebele mand",
                price=Decimal("49.99"),
                image="mand.jpg",
                stock=10,
                category="manden",
            ),
            Product(
                id=2,
                name="Kralenketting",
                price=Decimal("29.99"),
                image="ketting.jpg",
                stock=5,
                category="sieraden",
            ),
            Product(
                id=3,
                name="Grote mand",
                price=Decimal("79.99"),
                image="grote-mand.jpg",
                stock=3,
                category="manden",
            ),
        ]

    def get_products_by_category(self, category: str) -> list[ProductResponseDTO]:
        normalized_category = category.strip().casefold()
        return [
            ProductResponseDTO.model_validate(product)
            for product in self._get_products()
            if product.category.casefold() == normalized_category
        ]

    def search_products(self, query: str) -> list[ProductResponseDTO]:
        search_term = query.strip().casefold()
        if not search_term:
            return []

        return [
            ProductResponseDTO.model_validate(product)
            for product in self._get_products()
            if search_term in product.name.casefold()
        ]
