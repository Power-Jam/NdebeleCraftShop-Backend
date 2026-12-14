import sqlite3
from collections.abc import Generator
from contextlib import closing, contextmanager
from pathlib import Path

from app.exception.StorageUnavailableException import StorageUnavailable

DATABASE_PATH = Path(__file__).resolve().parents[2] / "database" / "database.db"

ORDER_ADDRESS_COLUMNS = {
    "created_at": "TEXT",
    "address_line1": "TEXT NOT NULL DEFAULT ''",
    "address_line2": "TEXT NOT NULL DEFAULT ''",
    "suburb": "TEXT NOT NULL DEFAULT ''",
    "city": "TEXT NOT NULL DEFAULT ''",
    "postal_code": "TEXT NOT NULL DEFAULT ''",
    "country": "TEXT NOT NULL DEFAULT 'ZA'",
}


class Database:
    def __init__(self, database_path: Path = DATABASE_PATH) -> None:
        self._path = database_path.resolve()
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise StorageUnavailable() from exc
        self._initialize()

    @contextmanager
    def connect(self) -> Generator[sqlite3.Connection, None, None]:
        try:
            with closing(
                sqlite3.connect(self._path, timeout=10, isolation_level=None)
            ) as connection:
                connection.execute("PRAGMA foreign_keys = ON")
                yield connection
        except (sqlite3.Error, OSError) as exc:
            raise StorageUnavailable() from exc

    @contextmanager
    def transaction(self) -> Generator[sqlite3.Connection, None, None]:
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                yield connection
                connection.commit()
            except BaseException:
                connection.rollback()
                raise

    def _initialize(self) -> None:
        with self.transaction() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS users ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, "
                "email TEXT NOT NULL COLLATE NOCASE UNIQUE, password_hash TEXT NOT NULL)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS products ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, price TEXT NOT NULL, "
                "image TEXT NOT NULL, stock INTEGER NOT NULL "
                "CHECK(stock >= 0 AND typeof(stock) = 'integer'), "
                "reorder_threshold INTEGER NOT NULL CHECK(reorder_threshold >= 0), "
                "category TEXT NOT NULL, is_deleted INTEGER NOT NULL DEFAULT 0)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS orders ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, "
                "email TEXT NOT NULL, province TEXT NOT NULL, "
                "status TEXT NOT NULL "
                "CHECK(status IN ('pending','completed','returned','cancelled')))"
            )
            product_columns = {
                row[1] for row in connection.execute("PRAGMA table_info(products)")
            }
            for column, definition in {
                "image_data": "BLOB",
                "image_content_type": "TEXT",
                "maker": "TEXT NOT NULL DEFAULT ''",
                "description": "TEXT NOT NULL DEFAULT ''",
                "is_ceremonial_item": (
                    "INTEGER NOT NULL DEFAULT 0 CHECK(is_ceremonial_item IN (0, 1))"
                ),
                "is_made_to_order": (
                    "INTEGER NOT NULL DEFAULT 0 CHECK(is_made_to_order IN (0, 1))"
                ),
                "is_active": "INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0, 1))",
                "unit_cost": "TEXT NOT NULL DEFAULT '0'",
            }.items():
                if column not in product_columns:
                    connection.execute(
                        f"ALTER TABLE products ADD COLUMN {column} {definition}"
                    )
            existing_columns = {
                row[1] for row in connection.execute("PRAGMA table_info(orders)")
            }
            for name, definition in ORDER_ADDRESS_COLUMNS.items():
                if name not in existing_columns:
                    connection.execute(f"ALTER TABLE orders ADD COLUMN {name} {definition}")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS order_items ("
                "order_id INTEGER NOT NULL REFERENCES orders(id), "
                "product_id INTEGER NOT NULL REFERENCES products(id), "
                "name TEXT NOT NULL, price TEXT NOT NULL, "
                "quantity INTEGER NOT NULL CHECK(quantity > 0), "
                "PRIMARY KEY (order_id, product_id))"
            )
            item_columns = {
                row[1] for row in connection.execute("PRAGMA table_info(order_items)")
            }
            if "stock_deducted" not in item_columns:
                connection.execute(
                    "ALTER TABLE order_items ADD COLUMN stock_deducted "
                    "INTEGER NOT NULL DEFAULT 1 CHECK(stock_deducted IN (0, 1))"
                )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS ceremonial_orders ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, "
                "email TEXT NOT NULL, reason TEXT NOT NULL, "
                "product_id INTEGER NOT NULL REFERENCES products(id), "
                "product_name TEXT NOT NULL, "
                "quantity INTEGER NOT NULL CHECK(quantity > 0), created_at TEXT NOT NULL)"
            )
            ceremonial_columns = {
                row[1] for row in connection.execute("PRAGMA table_info(ceremonial_orders)")
            }
            if "status" not in ceremonial_columns:
                connection.execute(
                    "ALTER TABLE ceremonial_orders ADD COLUMN status "
                    "TEXT NOT NULL DEFAULT 'pending' "
                    "CHECK(status IN ('pending','contacted','closed'))"
                )
