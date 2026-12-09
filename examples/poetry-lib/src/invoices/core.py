from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal


@dataclass(frozen=True)
class Line:
    description: str
    quantity: int
    unit_price: Decimal


def total(lines: list[Line], vat_rate: Decimal = Decimal("0.20")) -> Decimal:
    """Sum of the lines plus VAT, rounded to cents."""
    net = sum((line.quantity * line.unit_price for line in lines), Decimal(0))
    return (net * (1 + vat_rate)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
