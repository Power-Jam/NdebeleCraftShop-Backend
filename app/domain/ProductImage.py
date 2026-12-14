from dataclasses import dataclass


@dataclass
class ProductImage:
    data: bytes
    content_type: str
