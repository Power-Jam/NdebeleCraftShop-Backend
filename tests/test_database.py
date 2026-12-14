import unittest
import sqlite3
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from app.database.Database import Database
from app.repository.OrderRepository import OrderRepository
from app.repository.ProductRepository import ProductRepository
from app.repository.UserRepository import UserRepository
from app.security.passwords import hash_password


class DatabaseTests(unittest.TestCase):
    def test_new_database_has_no_example_data(self) -> None:
        with TemporaryDirectory() as directory:
            database = Database(Path(directory) / "database.db")
            self.assertEqual(ProductRepository(database).get_products(), [])
            self.assertEqual(OrderRepository(database).get_orders(), [])
            with database.connect() as connection:
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM users").fetchone()[0], 0)

    def test_repositories_share_one_persistent_database(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "database.db"
            database = Database(path)
            product = ProductRepository(database).create_product(
                "Eigen product", Decimal("12.50"), 4, 1, "Eigen categorie",
                maker="Eigen maker", description="Eigen beschrijving",
                isCeremonialItem=False,
                unitCost=Decimal("4.1234"),
            )
            user = UserRepository(database).create_admin(
                "Admin", "admin@example.com", hash_password("Database-test-password-123!")
            )
            order = OrderRepository(database).create_order(
                "Klant", "klant@example.com", "Gauteng", {product.id: 2},
                address_line1="Teststraat 1", city="Pretoria", postal_code="0083",
            )
            reopened = Database(path)
            self.assertEqual(OrderRepository(reopened).get_order(order.id), order)
            self.assertEqual(UserRepository(reopened).get_user_by_email(user.email), user)
            persisted = ProductRepository(reopened).get_product(product.id)
            self.assertIsNotNone(persisted)
            if persisted is not None:
                self.assertEqual(persisted.stock, 2)
                self.assertEqual(persisted.maker, "Eigen maker")
                self.assertEqual(persisted.description, "Eigen beschrijving")
                self.assertIs(persisted.isCeremonialItem, False)
                self.assertEqual(persisted.unitCost, Decimal("4.1234"))
            self.assertEqual([file.name for file in Path(directory).glob("*.db")], ["database.db"])

    def test_made_to_order_product_survives_database_reopening(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "database.db"
            product = ProductRepository(Database(path)).create_product(
                "Op bestelling", Decimal("100.00"), 0, 0, "Test",
                "Testmaker", "Testbeschrijving", isMadeToOrder=True,
            )
            persisted = ProductRepository(Database(path)).get_product(product.id)
            self.assertEqual(persisted, product)
            assert persisted is not None
            self.assertEqual(persisted.stock, 0)
            self.assertIs(persisted.isMadeToOrder, True)

    def test_existing_orders_are_preserved_when_address_columns_are_added(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "database.db"
            with closing(sqlite3.connect(path)) as connection, connection:
                connection.execute(
                    "CREATE TABLE orders (id INTEGER PRIMARY KEY, name TEXT, email TEXT, "
                    "province TEXT, status TEXT)"
                )
                connection.execute(
                    "INSERT INTO orders VALUES (1, 'Legacy customer', 'legacy@example.com', 'Gauteng', 'pending')"
                )
            database = Database(path)
            order = OrderRepository(database).get_order(1)
            self.assertEqual(order.name, "Legacy customer")
            self.assertEqual(order.email, "legacy@example.com")
            self.assertIsNone(order.created_at)
            self.assertEqual(order.address_line1, "")
            self.assertEqual(order.country, "ZA")
            self.assertEqual(OrderRepository(Database(path)).get_order(1), order)
