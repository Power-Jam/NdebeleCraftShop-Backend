from enum import StrEnum


class CeremonialOrderStatus(StrEnum):
    PENDING = "pending"
    CONTACTED = "contacted"
    CLOSED = "closed"
