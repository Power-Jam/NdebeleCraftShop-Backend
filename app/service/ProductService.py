import warnings
from io import BytesIO
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from app.domain.Product import Product
from app.domain.ProductImage import ProductImage
from app.dto.ProductRequest import ProductRequest
from app.dto.ProductResponse import ProductResponse
from app.exception.InvalidProductImageException import InvalidProductImage
from app.exception.ProductImageNotFoundException import ProductImageNotFound
from app.exception.ProductImageTooLargeException import ProductImageTooLarge
from app.exception.ProductNotFoundException import ProductNotFound
from app.repository.ProductRepository import ProductRepository

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
IMAGE_CONTENT_TYPES = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
PLACEHOLDER_IMAGE = (
    Path(__file__).resolve().parents[1] / "static" / "product-placeholder.svg"
).read_bytes()


class ProductService:
    def __init__(self, repository: ProductRepository) -> None:
        self._repository = repository

    def get_products(self) -> list[ProductResponse]:
        return [
            ProductResponse.model_validate(product)
            for product in self._repository.get_products()
        ]

    def get_admin_products(self) -> list[ProductResponse]:
        return [
            ProductResponse.model_validate(product)
            for product in self._repository.get_products(include_inactive=True)
        ]

    def get_admin_product(self, product_id: int) -> ProductResponse:
        product = self._repository.get_product(product_id, include_inactive=True)
        if product is None:
            raise ProductNotFound(product_id)
        return ProductResponse.model_validate(product)

    def get_categories(self) -> list[str]:
        categories: dict[str, str] = {}
        for category in self._repository.get_categories():
            category = category.strip()
            if category:
                categories.setdefault(category.casefold(), category)
        return sorted(categories.values(), key=str.casefold)

    def get_products_by_category(self, category: str) -> list[ProductResponse]:
        normalized_category = category.strip().casefold()
        return [
            ProductResponse.model_validate(product)
            for product in self._repository.get_products()
            if product.category.casefold() == normalized_category
        ]

    def search_products(self, query: str) -> list[ProductResponse]:
        search_term = query.strip().casefold()
        if not search_term:
            return []

        return [
            ProductResponse.model_validate(product)
            for product in self._repository.get_products()
            if search_term in product.name.casefold()
        ]

    def get_product(self, product_id: int) -> ProductResponse:
        product = self._repository.get_product(product_id)
        if product is None:
            raise ProductNotFound(product_id)
        return ProductResponse.model_validate(product)

    def create_product(self, create: ProductRequest) -> ProductResponse:
        product = self._repository.create_product(
            name=create.name,
            price=create.price,
            unitCost=create.unitCost,
            stock=create.stock,
            reorderThreshold=create.reorderThreshold,
            category=create.category,
            maker=create.maker,
            description=create.description,
            isCeremonialItem=create.isCeremonialItem,
            isMadeToOrder=create.isMadeToOrder,
            isActive=create.isActive,
        )
        return ProductResponse.model_validate(product)

    def update_product(
        self, product_id: int, update: ProductRequest
    ) -> ProductResponse:
        product = Product(
            id=product_id,
            name=update.name,
            price=update.price,
            unitCost=update.unitCost,
            image=f"/api/products/{product_id}/image",
            stock=update.stock,
            reorderThreshold=update.reorderThreshold,
            category=update.category,
            maker=update.maker,
            description=update.description,
            isCeremonialItem=update.isCeremonialItem,
            isMadeToOrder=update.isMadeToOrder,
            isActive=update.isActive,
        )
        updated_product = self._repository.update_product(product)
        if updated_product is None:
            raise ProductNotFound(product_id)
        return ProductResponse.model_validate(updated_product)

    def delete_product(self, product_id: int) -> None:
        if not self._repository.delete_product(product_id):
            raise ProductNotFound(product_id)

    def upload_image(self, product_id: int, data: bytes) -> ProductResponse:
        if len(data) > MAX_IMAGE_BYTES:
            raise ProductImageTooLarge()
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(BytesIO(data)) as image:
                    content_type = IMAGE_CONTENT_TYPES.get(image.format or "")
                    if content_type is None:
                        raise InvalidProductImage()
                    if image.width * image.height > MAX_IMAGE_PIXELS:
                        raise ProductImageTooLarge()
                    image.verify()
                with Image.open(BytesIO(data)) as image:
                    image.load()
        except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
            raise ProductImageTooLarge() from exc
        except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
            raise InvalidProductImage() from exc
        product = self._repository.save_image(product_id, ProductImage(data, content_type))
        return ProductResponse.model_validate(product)

    def get_image(self, product_id: int, *, include_inactive: bool = False) -> ProductImage:
        try:
            return self._repository.get_image(product_id, include_inactive=include_inactive)
        except ProductImageNotFound:
            return ProductImage(PLACEHOLDER_IMAGE, "image/svg+xml")
