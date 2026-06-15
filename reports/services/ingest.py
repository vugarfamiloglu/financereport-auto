"""Spreadsheet ingestion with pandas.

Reads an uploaded ``.xlsx`` / ``.csv``, maps loosely-named columns, infers the
kind from a type column or the amount sign, runs the smart categorizer for any
row missing a category, converts to the base currency, and persists rows as
``Transaction`` records.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

import pandas as pd

from reports.models import CashFlowSection, Company, Kind, Source, Transaction
from reports.services import logger
from reports.services.categorize import categorize
from reports.services.currency import rate_map, to_base

COLUMN_SYNONYMS = {
    "date": {"date", "transaction date", "txn date", "posted", "day"},
    "description": {"description", "desc", "memo", "details", "narrative", "name"},
    "amount": {"amount", "value", "total", "sum", "debit/credit", "money"},
    "currency": {"currency", "curr", "ccy"},
    "kind": {"kind", "type", "direction", "flow"},
    "category": {"category", "cat", "account"},
    "counterparty": {"counterparty", "vendor", "customer", "party", "payee"},
}


@dataclass
class IngestResult:
    created: int = 0
    auto_categorized: int = 0
    skipped: int = 0
    errors: list[str] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.errors is None:
            self.errors = []


def _resolve_columns(df: pd.DataFrame) -> dict[str, str]:
    lookup = {str(c).strip().lower(): c for c in df.columns}
    resolved: dict[str, str] = {}
    for field, names in COLUMN_SYNONYMS.items():
        for name in names:
            if name in lookup:
                resolved[field] = lookup[name]
                break
    return resolved


def read_spreadsheet(file_obj, filename: str) -> pd.DataFrame:
    name = (filename or "").lower()
    if name.endswith(".csv"):
        return pd.read_csv(file_obj)
    return pd.read_excel(file_obj)  # openpyxl engine


def ingest_dataframe(company: Company, df: pd.DataFrame) -> IngestResult:
    result = IngestResult()
    cols = _resolve_columns(df)
    if "date" not in cols or "amount" not in cols:
        result.errors.append("Spreadsheet must include at least a 'date' and an 'amount' column.")
        return result

    rates = rate_map()
    base = company.base_currency
    rules = None  # categorize() will load rules lazily on first call

    for i, row in df.iterrows():
        try:
            raw_amount = row[cols["amount"]]
            if pd.isna(raw_amount) or pd.isna(row[cols["date"]]):
                result.skipped += 1
                continue
            amount = Decimal(str(raw_amount))
            tx_date = pd.to_datetime(row[cols["date"]]).date()
            description = str(row[cols["description"]]) if "description" in cols and not pd.isna(row[cols["description"]]) else "Imported transaction"
            counterparty = str(row[cols["counterparty"]]) if "counterparty" in cols and not pd.isna(row[cols["counterparty"]]) else ""
            currency = str(row[cols["currency"]]).upper()[:3] if "currency" in cols and not pd.isna(row[cols["currency"]]) else base

            hint = None
            if "kind" in cols and not pd.isna(row[cols["kind"]]):
                token = str(row[cols["kind"]]).strip().lower()
                hint = Kind.INCOME if token in {"income", "credit", "in", "revenue", "+"} else Kind.EXPENSE if token in {"expense", "debit", "out", "cost", "-"} else None
            if hint is None:
                hint = Kind.INCOME if amount >= 0 else Kind.EXPENSE

            provided_category = str(row[cols["category"]]).strip() if "category" in cols and not pd.isna(row[cols["category"]]) else ""
            cat = categorize(description, amount, hint_kind=hint, rules=rules)
            if rules is None:
                from reports.models import CategoryRule
                rules = list(CategoryRule.objects.all())

            category = provided_category or cat.category
            auto = not provided_category
            section = cat.cash_flow_section if cat.matched else CashFlowSection.OPERATING

            abs_amount = abs(amount)
            Transaction.objects.create(
                company=company, date=tx_date, description=description[:240], counterparty=counterparty[:160],
                kind=hint, category=category[:60], cash_flow_section=section, currency=currency,
                amount=abs_amount, amount_base=to_base(abs_amount, currency, rates),
                source=Source.IMPORT, auto_categorized=auto,
            )
            result.created += 1
            if auto:
                result.auto_categorized += 1
        except (InvalidOperation, ValueError, TypeError) as exc:
            result.errors.append(f"Row {int(i) + 2}: {exc}")
            result.skipped += 1

    logger.info("ingest", f"Imported {result.created} transactions ({result.auto_categorized} auto-categorized), {result.skipped} skipped")
    return result
