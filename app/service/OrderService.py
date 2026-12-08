class OrderService:
    def get_orders(self) -> list[dict[str, int | str]]:
        # Temporary example data; replace this with a repository call later.
        return [
            {"id": 1, "status": "pending"},
            {"id": 2, "status": "shipped"},
        ]

    def get_order(self, order_id: int) -> dict[str, int | str] | None:
        for order in self.get_orders():
            if order["id"] == order_id:
                return order

        return None
