class CeremonialProductRequired(Exception):
    def __init__(self, product_id: int) -> None:
        super().__init__(f"Product {product_id} is geen ceremonial item")
