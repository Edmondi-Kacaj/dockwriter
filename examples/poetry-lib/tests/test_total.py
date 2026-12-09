from decimal import Decimal

from invoices import Line, total


def test_total_with_vat():
    lines = [Line("widget", 2, Decimal("10.00")), Line("gadget", 1, Decimal("5.50"))]
    assert total(lines) == Decimal("30.60")
