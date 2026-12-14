class ProductImageTooLarge(Exception):
    def __init__(self) -> None:
        super().__init__("De afbeelding mag maximaal 5 MiB en 20 miljoen pixels bevatten")
