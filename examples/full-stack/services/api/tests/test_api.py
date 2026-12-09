from shop_api.main import list_orders


def test_list_orders():
    assert list_orders()[0] == {"id": 1, "item": "book", "quantity": 2}
