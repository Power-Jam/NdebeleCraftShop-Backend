class InsufficientStock(Exception):
    def __init__(self, product_id: int) -> None:
        super().__init__(f"Onvoldoende voorraad voor product {product_id}")
