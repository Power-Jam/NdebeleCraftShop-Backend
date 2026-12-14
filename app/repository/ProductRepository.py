from decimal import Decimal
from typing import cast

from app.database.Database import Database
from app.domain.Product import Product
from app.domain.ProductImage import ProductImage
from app.exception.ProductImageNotFoundException import ProductImageNotFound
from app.exception.ProductNotFoundException import ProductNotFound

ProductRow = tuple[int, str, str, str, int, int, str, str, str, int, int, int, str]
PRODUCT_COLUMNS = (
    "id, name, price, CASE WHEN is_active = 1 THEN '/api/products/' "
    "ELSE '/api/admin/products/' END || id || '/image', "
    "stock, reorder_threshold, category, maker, description, is_ceremonial_item, "
    "is_made_to_order, is_active, unit_cost"
)


class ProductRepository:
    def __init__(self, database: Database) -> None:
        self._database = database

    @staticmethod
    def _from_row(row: ProductRow) -> Product:
        return Product(
            id=row[0],
            name=row[1],
            price=Decimal(row[2]),
            image=row[3],
            stock=0 if row[10] else row[4],
            reorderThreshold=row[5],
            category=row[6],
            maker=row[7],
            description=row[8],
            isCeremonialItem=bool(row[9]),
            isMadeToOrder=bool(row[10]),
            isActive=bool(row[11]),
            unitCost=Decimal(row[12]),
        )

    def get_products(self, *, include_inactive: bool = False) -> list[Product]:
        with self._database.connect() as connection:
            rows = cast(
                list[ProductRow],
                connection.execute(
                    f"SELECT {PRODUCT_COLUMNS} FROM products "
                    "WHERE is_deleted = 0 AND (is_active = 1 OR ? = 1) ORDER BY id",
                    (int(include_inactive),),
                ).fetchall(),
            )
        return [self._from_row(row) for row in rows]

    def get_categories(self) -> list[str]:
        with self._database.connect() as connection:
            rows = cast(
                list[tuple[str]],
                connection.execute(
                    "SELECT DISTINCT category FROM products "
                    "WHERE is_deleted = 0 AND is_active = 1 ORDER BY category"
                ).fetchall(),
            )
        return [row[0] for row in rows]

    def create_product(
        self,
        name: str,
        price: Decimal,
        stock: int,
        reorderThreshold: int,
        category: str,
        maker: str,
        description: str,
        isCeremonialItem: bool = False,
        isMadeToOrder: bool = False,
        isActive: bool = True,
        unitCost: Decimal = Decimal("0"),
    ) -> Product:
        with self._database.transaction() as connection:
            result = connection.execute(
                "INSERT INTO products "
                "(name, price, image, stock, reorder_threshold, category, maker, description, "
                "is_ceremonial_item, is_made_to_order, is_active, unit_cost) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    name, str(price), "", 0 if isMadeToOrder else stock,
                    reorderThreshold, category, maker, description,
                    int(isCeremonialItem), int(isMadeToOrder), int(isActive),
                    str(unitCost),
                ),
            )
            product_id = result.lastrowid
            if product_id is None:
                raise RuntimeError("Product werd niet opgeslagen")
            return Product(
                product_id, name, price,
                f"/api/{'products' if isActive else 'admin/products'}/{product_id}/image",
                0 if isMadeToOrder else stock, reorderThreshold, category,
                maker, description, isCeremonialItem, isMadeToOrder, isActive, unitCost,
            )

    def get_product(
        self, product_id: int, *, include_inactive: bool = False
    ) -> Product | None:
        if not 0 < product_id <= 2**63 - 1:
            return None
        with self._database.connect() as connection:
            row = cast(
                ProductRow | None,
                connection.execute(
                    f"SELECT {PRODUCT_COLUMNS} FROM products "
                    "WHERE id = ? AND is_deleted = 0 AND (is_active = 1 OR ? = 1)",
                    (product_id, int(include_inactive)),
                ).fetchone(),
            )
        return None if row is None else self._from_row(row)

    def update_product(self, product: Product) -> Product | None:
        if not 0 < product.id <= 2**63 - 1:
            return None
        with self._database.transaction() as connection:
            result = connection.execute(
                "UPDATE products SET name = ?, price = ?, stock = ?, "
                "reorder_threshold = ?, category = ?, maker = ?, description = ?, "
                "is_ceremonial_item = ?, is_made_to_order = ?, is_active = ?, unit_cost = ? "
                "WHERE id = ? AND is_deleted = 0",
                (
                    product.name,
                    str(product.price),
                    0 if product.isMadeToOrder else product.stock,
                    product.reorderThreshold,
                    product.category,
                    product.maker,
                    product.description,
                    int(product.isCeremonialItem),
                    int(product.isMadeToOrder),
                    int(product.isActive),
                    str(product.unitCost),
                    product.id,
                ),
            )
            if result.rowcount != 1:
                return None
            row = cast(
                ProductRow,
                connection.execute(
                    f"SELECT {PRODUCT_COLUMNS} FROM products WHERE id = ?", (product.id,)
                ).fetchone(),
            )
            return self._from_row(row)

    def save_image(self, product_id: int, image: ProductImage) -> Product:
        with self._database.transaction() as connection:
            result = connection.execute(
                "UPDATE products SET image_data = ?, image_content_type = ? "
                "WHERE id = ? AND is_deleted = 0",
                (image.data, image.content_type, product_id),
            )
            if result.rowcount != 1:
                raise ProductNotFound(product_id)
            row = cast(
                ProductRow,
                connection.execute(
                    f"SELECT {PRODUCT_COLUMNS} FROM products WHERE id = ?", (product_id,)
                ).fetchone(),
            )
            return self._from_row(row)

    def get_image(
        self, product_id: int, *, include_inactive: bool = False
    ) -> ProductImage:
        with self._database.connect() as connection:
            row = cast(
                tuple[bytes | None, str | None] | None,
                connection.execute(
                    "SELECT image_data, image_content_type FROM products "
                    "WHERE id = ? AND is_deleted = 0 AND (is_active = 1 OR ? = 1)",
                    (product_id, int(include_inactive)),
                ).fetchone(),
            )
        if row is None:
            raise ProductNotFound(product_id)
        if row[0] is None or row[1] is None:
            raise ProductImageNotFound(product_id)
        return ProductImage(row[0], row[1])

    def delete_product(self, product_id: int) -> bool:
        if not 0 < product_id <= 2**63 - 1:
            return False
        with self._database.transaction() as connection:
            result = connection.execute(
                "UPDATE products SET is_deleted = 1 WHERE id = ? AND is_deleted = 0",
                (product_id,),
            )
            return result.rowcount == 1
