from dataclasses import dataclass, field


@dataclass
class User:
    id: int
    name: str
    email: str
    password_hash: str = field(repr=False)
