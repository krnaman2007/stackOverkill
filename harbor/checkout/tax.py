"""Sales tax. Rates are in basis points (1% = 100)."""

RATES = {"standard": 825, "reduced": 250, "exempt": 0}



from harbor.checkout.money import round_half_up


def tax_by_class(lines):
    totals = {}

    for tax_class, cents in lines:
        totals[tax_class] = totals.get(tax_class, 0) + cents

    return {
        tax_class: round_half_up(total * RATES[tax_class], 10000)
        for tax_class, total in totals.items()
    }


def tax_for(lines) -> int:
    """lines is an iterable of (tax_class, taxable_cents)."""
    return sum(tax_by_class(lines).values())

