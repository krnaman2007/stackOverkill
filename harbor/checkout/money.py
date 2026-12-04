"""Money helpers. Every amount in the platform is an integer number of cents."""

import re

_AMOUNT = re.compile(r"^(-)?(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?$")


def parse_amount(text: str) -> int:
    """Turn a price string from the catalog feed into cents."""
    match = _AMOUNT.match(text.strip())
    if match is None:
        raise ValueError(f"not a money amount: {text!r}")
    sign, whole, fraction = match.groups()
<<<<<<< HEAD
    cents = int(whole.replace(",", "")) * 100 + int(fraction or 0)
=======
    cents = int(whole.replace(",", "")) * 100 + int((fraction or "").ljust(2, "0"))
>>>>>>> 08c089e41ecf5307076ae7e621ea9b2aaa8af518
    return -cents if sign else cents


def round_half_up(numerator: int, denominator: int) -> int:
    """numerator / denominator as a whole number, halves rounded away from zero."""
    quotient, remainder = divmod(abs(numerator), denominator)
    if remainder * 2 >= denominator:
        quotient += 1
    return quotient if numerator >= 0 else -quotient


def format_amount(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    return f"{sign}{abs(cents) // 100:,}.{abs(cents) % 100:02d}"
