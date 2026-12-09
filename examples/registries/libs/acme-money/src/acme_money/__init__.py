from decimal import ROUND_HALF_EVEN, Decimal


def cents(amount: str | int | Decimal) -> int:
    """'12.345' -> 1234 (banker's rounding)."""
    value = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)
    return int(value * 100)


def fmt(cents_value: int, currency: str = "EUR") -> str:
    return f"{cents_value / 100:.2f} {currency}"
