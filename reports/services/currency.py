"""Multi-currency conversion against a single base currency."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

from reports.models import CurrencyRate

TWO_PLACES = Decimal("0.01")


def rate_map() -> dict[str, Decimal]:
    """Map of currency code -> value of one unit in the base currency."""
    return {r.code: r.rate_to_base for r in CurrencyRate.objects.all()}


def to_base(amount: Decimal, code: str, rates: dict[str, Decimal] | None = None) -> Decimal:
    rates = rates if rates is not None else rate_map()
    rate = rates.get(code, Decimal("1"))
    return (Decimal(amount) * rate).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def symbol_for(code: str) -> str:
    row = CurrencyRate.objects.filter(code=code).first()
    return row.symbol if row else "$"
