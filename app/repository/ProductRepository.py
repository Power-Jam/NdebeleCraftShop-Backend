from decimal import Decimal
from threading import Lock

from app.domain.Product import Product


class ProductRepository:
    """Temporary in-memory storage; data resets when the process restarts."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._products: dict[int, Product] = {
            1: Product(
                id=1,
                name="Ndebele mand",
                price=Decimal("49.99"),
                image="mand.jpg",
                stock=10,
                reorderThreshold=3,
                category="manden",
            ),
            2: Product(
                id=2,
                name="Kralenketting",
                price=Decimal("29.99"),
                image="ketting.jpg",
                stock=5,
                reorderThreshold=2,
                category="sieraden",
            ),
            3: Product(
                id=3,
                name="Grote mand",
                price=Decimal("79.99"),
                image="grote-mand.jpg",
                stock=3,
                reorderThreshold=1,
                category="manden",
            ),
        }

    def get_products(self) -> list[Product]:
        with self._lock:
            return list(self._products.values())

    def get_product(self, product_id: int) -> Product | None:
        with self._lock:
            return self._products.get(product_id)

    def update_product(self, product: Product) -> Product | None:
        with self._lock:
            if product.id not in self._products:
                return None
            self._products[product.id] = product
            return product

    def delete_product(self, product_id: int) -> bool:
        with self._lock:
            return self._products.pop(product_id, None) is not None
