import sqlite3
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from typing import cast

from app.database.Database import Database
from app.domain.Order import Order
from app.domain.OrderItem import OrderItem
from app.domain.enum.OrderStatusEnum import OrderStatus
from app.exception.CeremonialOrderRequiredException import CeremonialOrderRequired
from app.exception.InsufficientStockException import InsufficientStock
from app.exception.OrderNotFoundException import OrderNotFound
from app.exception.OrderStatusConflictException import OrderStatusConflict
from app.exception.ProductNotFoundException import ProductNotFound

ORDER_COLUMNS = (
    "id, name, email, province, status, created_at, address_line1, address_line2, "
    "suburb, city, postal_code, country"
)


class OrderRepository:
    def __init__(self, database: Database) -> None:
        self._database = database

    @staticmethod
    def _from_row(connection: sqlite3.Connection, row: sqlite3.Row) -> Order:
        items = cast(
            list[sqlite3.Row],
            connection.execute(
                "SELECT product_id, name, price, quantity FROM order_items "
                "WHERE order_id = ? ORDER BY product_id",
                (row["id"],),
            ).fetchall(),
        )
        return Order(
            id=row["id"],
            name=row["name"],
            email=row["email"],
            province=row["province"],
            status=OrderStatus(row["status"]),
            created_at=datetime.fromisoformat(row["created_at"]) if row["created_at"] else None,
            address_line1=row["address_line1"],
            address_line2=row["address_line2"],
            suburb=row["suburb"],
            city=row["city"],
            postal_code=row["postal_code"],
            country=row["country"],
            products=[
                OrderItem(
                    product_id=item["product_id"],
                    name=item["name"],
                    price=Decimal(item["price"]),
                    quantity=item["quantity"],
                )
                for item in items
            ],
        )

    def get_orders(self, status: OrderStatus | None = None) -> list[Order]:
        query = f"SELECT {ORDER_COLUMNS} FROM orders"
        parameters: tuple[str, ...] = ()
        if status is not None:
            query += " WHERE status = ?"
            parameters = (status.value,)
        with self._database.connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = cast(
                list[sqlite3.Row],
                connection.execute(query + " ORDER BY id DESC", parameters).fetchall(),
            )
            return [self._from_row(connection, row) for row in rows]

    def get_order(self, order_id: int) -> Order:
        with self._database.connect() as connection:
            return self._get_order(connection, order_id)

    def _get_order(self, connection: sqlite3.Connection, order_id: int) -> Order:
        connection.row_factory = sqlite3.Row
        row = cast(
            sqlite3.Row | None,
            connection.execute(
                f"SELECT {ORDER_COLUMNS} FROM orders WHERE id = ?",
                (order_id,),
            ).fetchone(),
        )
        if row is None:
            raise OrderNotFound(order_id)
        return self._from_row(connection, row)

    def create_order(
        self,
        name: str,
        email: str,
        province: str,
        quantities: dict[int, int],
        *,
        address_line1: str,
        city: str,
        postal_code: str,
        address_line2: str = "",
        suburb: str = "",
        country: str = "ZA",
    ) -> Order:
        with self._database.transaction() as connection:
            items: list[OrderItem] = []
            made_to_order: set[int] = set()
            for product_id, quantity in quantities.items():
                row = cast(
                    tuple[str, str, int, int, int] | None,
                    connection.execute(
                        "SELECT name, price, stock, is_made_to_order, is_ceremonial_item "
                        "FROM products "
                        "WHERE id = ? AND is_deleted = 0 AND is_active = 1",
                        (product_id,),
                    ).fetchone(),
                )
                if row is None:
                    raise ProductNotFound(product_id)
                if row[4]:
                    raise CeremonialOrderRequired(product_id)
                if row[3]:
                    made_to_order.add(product_id)
                elif row[2] < quantity:
                    raise InsufficientStock(product_id)
                items.append(OrderItem(product_id, row[0], Decimal(row[1]), quantity))
            created_at = datetime.now(UTC)
            result = connection.execute(
                "INSERT INTO orders (name, email, province, status, created_at, address_line1, "
                "address_line2, suburb, city, postal_code, country) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    name, email, province, OrderStatus.PENDING.value,
                    created_at.isoformat(), address_line1, address_line2,
                    suburb, city, postal_code, country,
                ),
            )
            order_id = result.lastrowid
            if order_id is None:
                raise RuntimeError("Bestelling werd niet opgeslagen")
            for item in items:
                connection.execute(
                    "INSERT INTO order_items "
                    "(order_id, product_id, name, price, quantity, stock_deducted) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        order_id, item.product_id, item.name, str(item.price),
                        item.quantity, int(item.product_id not in made_to_order),
                    ),
                )
                connection.execute(
                    "UPDATE products SET stock = stock - ? "
                    "WHERE id = ? AND is_made_to_order = 0",
                    (item.quantity, item.product_id),
                )
            return Order(
                order_id,
                name,
                email,
                province,
                products=items,
                created_at=created_at,
                address_line1=address_line1,
                address_line2=address_line2,
                suburb=suburb,
                city=city,
                postal_code=postal_code,
                country=country,
            )

    def update_status(
        self, order_id: int, expected: OrderStatus, requested: OrderStatus
    ) -> tuple[Order, bool]:
        with self._database.transaction() as connection:
            order = self._get_order(connection, order_id)
            if order.status == requested:
                return order, False
            if order.status != expected:
                raise OrderStatusConflict(order_id, order.status, requested)
            if requested in (OrderStatus.CANCELLED, OrderStatus.RETURNED):
                for item in order.products:
                    connection.execute(
                        "UPDATE products SET stock = stock + ? "
                        "WHERE id = ? AND is_made_to_order = 0 AND EXISTS ("
                        "SELECT 1 FROM order_items WHERE order_id = ? "
                        "AND product_id = products.id AND stock_deducted = 1)",
                        (item.quantity, item.product_id, order_id),
                    )
            connection.execute(
                "UPDATE orders SET status = ? WHERE id = ?", (requested.value, order_id)
            )
            return replace(order, status=requested), True
