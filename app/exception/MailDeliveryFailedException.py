class MailDeliveryFailed(Exception):
    def __init__(self) -> None:
        super().__init__("The email could not be sent")
