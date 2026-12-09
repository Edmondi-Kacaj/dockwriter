from notifier.main import receipt


def test_receipt():
    assert receipt("a@b.c", 500) == "To a@b.c: thanks for paying 5.00 EUR"
