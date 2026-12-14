class CeremonialOrderRequired(Exception):
    def __init__(self, product_id: int) -> None:
        super().__init__(f"Product {product_id} moet via een ceremonial aanvraag worden besteld")
