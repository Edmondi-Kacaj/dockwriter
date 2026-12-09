from shop_core import Order


def test_to_dict():
    assert Order(1, "book", 2).to_dict() == {"id": 1, "item": "book", "quantity": 2}
