from payments.main import charge


def test_charge():
    assert charge("19.99") == "charged 19.99 EUR"
