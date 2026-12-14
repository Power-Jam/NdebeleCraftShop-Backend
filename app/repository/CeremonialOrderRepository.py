import sqlite3
from datetime import UTC, datetime
from typing import cast

from app.database.Database import Database
from app.domain.CeremonialOrder import CeremonialOrder
from app.domain.enum.CeremonialOrderStatusEnum import CeremonialOrderStatus
from app.exception.CeremonialOrderNotFoundException import CeremonialOrderNotFound
from app.exception.CeremonialProductRequiredException import CeremonialProductRequired
from app.exception.ProductNotFoundException import ProductNotFound

CEREMONIAL_ORDER_COLUMNS = (
    "id, name, email, reason, product_id, product_name, quantity, created_at, status"
)


class CeremonialOrderRepository:
    def __init__(self, database: Database) -> None:
        self._database = database

    @staticmethod
    def _from_row(row: sqlite3.Row) -> CeremonialOrder:
        return CeremonialOrder(
            id=row["id"],
            name=row["name"],
            email=row["email"],
            reason=row["reason"],
            product_id=row["product_id"],
            product_name=row["product_name"],
            quantity=row["quantity"],
            created_at=datetime.fromisoformat(row["created_at"]),
            status=CeremonialOrderStatus(row["status"]),
        )

    def create_order(
        self, name: str, email: str, reason: str, product_id: int, quantity: int
    ) -> CeremonialOrder:
        with self._database.transaction() as connection:
            product = cast(
                tuple[str, int] | None,
                connection.execute(
                    "SELECT name, is_ceremonial_item FROM products "
                    "WHERE id = ? AND is_active = 1 AND is_deleted = 0",
                    (product_id,),
                ).fetchone(),
            )
            if product is None:
                raise ProductNotFound(product_id)
            if not product[1]:
                raise CeremonialProductRequired(product_id)
            created_at = datetime.now(UTC)
            result = connection.execute(
                "INSERT INTO ceremonial_orders "
                "(name, email, reason, product_id, product_name, quantity, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (name, email, reason, product_id, product[0], quantity, created_at.isoformat()),
            )
            order_id = result.lastrowid
            if order_id is None:
                raise RuntimeError("Ceremonial aanvraag werd niet opgeslagen")
            return CeremonialOrder(
                order_id, name, email, reason, product_id, product[0], quantity, created_at
            )

    def get_orders(self, status: CeremonialOrderStatus | None = None) -> list[CeremonialOrder]:
        query = f"SELECT {CEREMONIAL_ORDER_COLUMNS} FROM ceremonial_orders"
        parameters: tuple[str, ...] = ()
        if status is not None:
            query += " WHERE status = ?"
            parameters = (status.value,)
        with self._database.connect() as connection:
            connection.row_factory = sqlite3.Row
            rows = cast(
                list[sqlite3.Row],
                connection.execute(
                    query + " ORDER BY id DESC", parameters
                ).fetchall(),
            )
        return [self._from_row(row) for row in rows]

    def get_order(self, order_id: int) -> CeremonialOrder:
        with self._database.connect() as connection:
            connection.row_factory = sqlite3.Row
            row = cast(
                sqlite3.Row | None,
                connection.execute(
                    f"SELECT {CEREMONIAL_ORDER_COLUMNS} FROM ceremonial_orders WHERE id = ?",
                    (order_id,),
                ).fetchone(),
            )
        if row is None:
            raise CeremonialOrderNotFound(order_id)
        return self._from_row(row)

    def update_status(self, order_id: int, status: CeremonialOrderStatus) -> CeremonialOrder:
        with self._database.transaction() as connection:
            result = connection.execute(
                "UPDATE ceremonial_orders SET status = ? WHERE id = ?",
                (status.value, order_id),
            )
            if result.rowcount != 1:
                raise CeremonialOrderNotFound(order_id)
            connection.row_factory = sqlite3.Row
            row = cast(
                sqlite3.Row,
                connection.execute(
                    f"SELECT {CEREMONIAL_ORDER_COLUMNS} FROM ceremonial_orders WHERE id = ?",
                    (order_id,),
                ).fetchone(),
            )
            return self._from_row(row)

    def delete_order(self, order_id: int) -> None:
        with self._database.transaction() as connection:
            result = connection.execute(
                "DELETE FROM ceremonial_orders WHERE id = ?", (order_id,)
            )
            if result.rowcount != 1:
                raise CeremonialOrderNotFound(order_id)
