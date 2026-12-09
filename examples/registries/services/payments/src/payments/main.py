from acme_money import cents, fmt


def charge(amount: str) -> str:
    return f"charged {fmt(cents(amount))}"


def main() -> None:
    print(charge("19.99"))
