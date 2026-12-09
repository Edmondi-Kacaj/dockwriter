from acme_money import cents, fmt


def test_cents():
    assert cents("12.345") == 1234
    assert cents(3) == 300


def test_fmt():
    assert fmt(1999) == "19.99 EUR"
