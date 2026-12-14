class InvalidProductImage(Exception):
    def __init__(self) -> None:
        super().__init__("Upload een geldige JPEG-, PNG- of WebP-afbeelding")
