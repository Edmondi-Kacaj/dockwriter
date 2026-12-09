"""Models shared by the API and the worker."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Order:
    id: int
    item: str
    quantity: int

    def to_dict(self) -> dict[str, object]:
        return {"id": self.id, "item": self.item, "quantity": self.quantity}
