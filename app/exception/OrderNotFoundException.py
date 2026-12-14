class OrderNotFound(Exception):
    def __init__(self, order_id: int) -> None:
        super().__init__(f"Bestelling {order_id} niet gevonden")
