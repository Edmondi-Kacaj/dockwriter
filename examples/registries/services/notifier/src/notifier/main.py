from acme_money import fmt


def receipt(email: str, amount_cents: int) -> str:
    return f"To {email}: thanks for paying {fmt(amount_cents)}"


def main() -> None:
    print(receipt("ana@example.com", 1999))
