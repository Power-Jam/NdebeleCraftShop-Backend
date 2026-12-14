class CeremonialOrderNotFound(Exception):
    def __init__(self, order_id: int) -> None:
        super().__init__(f"Ceremonial aanvraag {order_id} niet gevonden")
