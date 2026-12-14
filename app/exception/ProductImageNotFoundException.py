class ProductImageNotFound(Exception):
    def __init__(self, product_id: int) -> None:
        super().__init__(f"Geen afbeelding gevonden voor product {product_id}")
