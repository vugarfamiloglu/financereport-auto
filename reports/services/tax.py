"""Tax calculation: flat or progressive income tax, plus a VAT estimate."""

from __future__ import annotations

from reports.models import TaxProfile


def default_profile() -> TaxProfile | None:
    return TaxProfile.objects.filter(is_default=True).first() or TaxProfile.objects.first()


def _progressive(taxable: float, brackets: list[dict]) -> float:
    """Apply marginal brackets: [{"upto": number|null, "rate": percent}, ...]."""
    tax = 0.0
    lower = 0.0
    for b in sorted(brackets, key=lambda x: (x.get("upto") is None, x.get("upto") or 0)):
        upto = b.get("upto")
        rate = float(b.get("rate", 0)) / 100.0
        ceiling = taxable if upto is None else min(taxable, float(upto))
        if ceiling > lower:
            tax += (ceiling - lower) * rate
            lower = ceiling
        if upto is not None and taxable <= float(upto):
            break
    return round(tax, 2)


def calculate(taxable: float, method: str, flat_rate: float = 0.0, brackets: list[dict] | None = None) -> dict:
    taxable = max(0.0, float(taxable or 0))
    if method == TaxProfile.Method.PROGRESSIVE and brackets:
        amount = _progressive(taxable, brackets)
    else:
        amount = round(taxable * float(flat_rate) / 100.0, 2)
    effective = round((amount / taxable * 100.0) if taxable else 0.0, 2)
    return {
        "amount": amount,
        "taxable_base": round(taxable, 2),
        "net_after": round(taxable - amount, 2),
        "effective_rate": effective,
        "method": method,
    }


def compute(net_before_tax: float, profile: TaxProfile | None = None, total_income: float = 0.0) -> dict:
    profile = profile or default_profile()
    if profile is None:
        result = calculate(net_before_tax, TaxProfile.Method.FLAT, flat_rate=20.0)
        result.update({"profile": "Default 20%", "vat_rate": 0.0, "vat": 0.0})
        return result

    result = calculate(
        net_before_tax,
        profile.method,
        flat_rate=float(profile.flat_rate),
        brackets=profile.brackets,
    )
    vat_rate = float(profile.vat_rate)
    result.update({
        "profile": profile.name,
        "vat_rate": vat_rate,
        "vat": round(float(total_income) * vat_rate / 100.0, 2),
    })
    return result
