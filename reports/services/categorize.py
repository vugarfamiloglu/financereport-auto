"""Smart categorization.

A deterministic keyword engine maps a free-text transaction description to a
kind (income/expense), a category and a cash-flow section. Rules live in the
``CategoryRule`` table (seeded with sensible defaults and editable), so the
behaviour is transparent and works fully offline — no external AI calls.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from reports.models import CashFlowSection, CategoryRule, Kind


@dataclass(frozen=True)
class Categorization:
    kind: str
    category: str
    cash_flow_section: str
    matched: str | None  # the keyword that matched, or None for a fallback


def _rules() -> list[CategoryRule]:
    return list(CategoryRule.objects.all())


def categorize(description: str, amount: Decimal | None = None, hint_kind: str | None = None,
               rules: list[CategoryRule] | None = None) -> Categorization:
    text = (description or "").lower()
    for rule in (rules if rules is not None else _rules()):
        if rule.keyword.lower() in text:
            if hint_kind and rule.kind != hint_kind:
                continue
            return Categorization(rule.kind, rule.category, rule.cash_flow_section, rule.keyword)

    # Fallback when nothing matches: lean on the kind hint or the amount sign.
    kind = hint_kind or (Kind.INCOME if (amount or 0) >= 0 else Kind.EXPENSE)
    if kind == Kind.INCOME:
        return Categorization(Kind.INCOME, "Other Income", CashFlowSection.OPERATING, None)
    return Categorization(Kind.EXPENSE, "Other Expense", CashFlowSection.OPERATING, None)
