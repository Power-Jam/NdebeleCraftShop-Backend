from decimal import Decimal

from app.database.Database import Database
from app.repository.ProductRepository import ProductRepository


def add_test_products(database: Database) -> None:
    """Fixtures for isolated test databases, never for the application database."""
    repository = ProductRepository(database)
    for name, price, stock, threshold, category in (
        ("Ndebele mand", "49.99", 10, 3, "manden"),
        ("Kralenketting", "29.99", 5, 2, "sieraden"),
        ("Grote mand", "79.99", 3, 1, "manden"),
    ):
        repository.create_product(
            name, Decimal(price), stock, threshold, category,
            maker="Testmaker", description="Testbeschrijving",
        )
