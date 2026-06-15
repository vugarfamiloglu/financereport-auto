"""Seed demo data: company, currencies, tax profile, category rules,
~18 months of multi-currency transactions and year-end balance sheets."""

from __future__ import annotations

import calendar
import random
from datetime import date
from decimal import Decimal

from django.core.management.base import BaseCommand

from reports.models import (
    BalanceItem, CashFlowSection, CategoryRule, Company, CurrencyRate, Kind, Source, TaxProfile, Transaction,
)
from reports.services.currency import to_base

CURRENCIES = [("USD", "$", "1"), ("EUR", "€", "1.08"), ("GBP", "£", "1.27"), ("AZN", "₼", "0.59")]

RULES = [
    ("product sales", Kind.INCOME, "Product Sales", CashFlowSection.OPERATING, 10),
    ("service", Kind.INCOME, "Service Revenue", CashFlowSection.OPERATING, 10),
    ("subscription", Kind.INCOME, "Subscriptions", CashFlowSection.OPERATING, 20),
    ("investment", Kind.INCOME, "Investment Income", CashFlowSection.INVESTING, 20),
    ("interest", Kind.INCOME, "Interest Income", CashFlowSection.FINANCING, 30),
    ("grant", Kind.INCOME, "Grants", CashFlowSection.OPERATING, 40),
    ("payroll", Kind.EXPENSE, "Payroll", CashFlowSection.OPERATING, 10),
    ("salary", Kind.EXPENSE, "Payroll", CashFlowSection.OPERATING, 10),
    ("marketing", Kind.EXPENSE, "Marketing", CashFlowSection.OPERATING, 15),
    ("advertis", Kind.EXPENSE, "Marketing", CashFlowSection.OPERATING, 15),
    ("rent", Kind.EXPENSE, "Rent", CashFlowSection.OPERATING, 20),
    ("utilit", Kind.EXPENSE, "Utilities", CashFlowSection.OPERATING, 20),
    ("software", Kind.EXPENSE, "Software", CashFlowSection.OPERATING, 25),
    ("cloud", Kind.EXPENSE, "Software", CashFlowSection.OPERATING, 25),
    ("supplier", Kind.EXPENSE, "Cost of Goods", CashFlowSection.OPERATING, 12),
    ("inventory", Kind.EXPENSE, "Cost of Goods", CashFlowSection.OPERATING, 12),
    ("travel", Kind.EXPENSE, "Travel", CashFlowSection.OPERATING, 30),
    ("equipment", Kind.EXPENSE, "Equipment", CashFlowSection.INVESTING, 30),
    ("loan", Kind.EXPENSE, "Loan Repayment", CashFlowSection.FINANCING, 35),
    ("dividend", Kind.EXPENSE, "Dividends", CashFlowSection.FINANCING, 35),
    ("tax", Kind.EXPENSE, "Taxes", CashFlowSection.OPERATING, 40),
]

# category -> (kind, section, monthly base amount, count/month, currencies)
INCOME_CATS = [
    ("Product Sales", CashFlowSection.OPERATING, 42000, 6, ["USD", "USD", "EUR"]),
    ("Service Revenue", CashFlowSection.OPERATING, 18000, 4, ["USD", "GBP"]),
    ("Subscriptions", CashFlowSection.OPERATING, 9000, 3, ["USD"]),
    ("Investment Income", CashFlowSection.INVESTING, 6000, 1, ["USD"]),
    ("Interest Income", CashFlowSection.FINANCING, 1200, 1, ["USD"]),
]
EXPENSE_CATS = [
    ("Payroll", CashFlowSection.OPERATING, 22000, 2, ["USD"]),
    ("Cost of Goods", CashFlowSection.OPERATING, 14000, 4, ["USD", "EUR"]),
    ("Marketing", CashFlowSection.OPERATING, 6500, 3, ["USD", "AZN"]),
    ("Rent", CashFlowSection.OPERATING, 4800, 1, ["USD"]),
    ("Utilities", CashFlowSection.OPERATING, 1400, 2, ["USD"]),
    ("Software", CashFlowSection.OPERATING, 2200, 3, ["USD"]),
    ("Travel", CashFlowSection.OPERATING, 1800, 2, ["EUR", "USD"]),
    ("Equipment", CashFlowSection.INVESTING, 3500, 1, ["USD"]),
    ("Loan Repayment", CashFlowSection.FINANCING, 2500, 1, ["USD"]),
]


class Command(BaseCommand):
    help = "Seed demo company, currencies, rules, transactions and balance sheets."

    def add_arguments(self, parser):
        parser.add_argument("--flush", action="store_true", help="Delete existing data first")

    def handle(self, *args, **options):
        rng = random.Random(42)
        if options["flush"]:
            for model in (Transaction, BalanceItem, CategoryRule, CurrencyRate, TaxProfile, Company):
                model.objects.all().delete()
            self.stdout.write("Flushed existing data.")

        for code, symbol, rate in CURRENCIES:
            CurrencyRate.objects.update_or_create(code=code, defaults={"symbol": symbol, "rate_to_base": Decimal(rate)})

        for kw, kind, cat, sec, prio in RULES:
            CategoryRule.objects.get_or_create(keyword=kw, defaults={"kind": kind, "category": cat, "cash_flow_section": sec, "priority": prio})

        TaxProfile.objects.update_or_create(
            name="Corporate (progressive)",
            defaults={
                "method": TaxProfile.Method.PROGRESSIVE,
                "brackets": [{"upto": 50000, "rate": 10}, {"upto": 250000, "rate": 18}, {"upto": None, "rate": 25}],
                "vat_rate": Decimal("18"),
                "is_default": True,
                "flat_rate": Decimal("20"),
            },
        )
        TaxProfile.objects.get_or_create(name="Flat 20%", defaults={"method": TaxProfile.Method.FLAT, "flat_rate": Decimal("20"), "vat_rate": Decimal("18")})

        company, _ = Company.objects.get_or_create(
            name="Northwind Holdings",
            defaults={
                "legal_name": "Northwind Holdings LLC", "tax_id": "NW-4471902",
                "address": "14 Harbor Street, Wilmington", "base_currency": "USD",
                "signatory_name": "Eleanor Vance", "signatory_title": "Chief Financial Officer",
            },
        )

        rates = {c.code: c.rate_to_base for c in CurrencyRate.objects.all()}
        Transaction.objects.filter(company=company, source=Source.SEED).delete()

        months = self._month_range(date(2025, 1, 1), date(2026, 6, 1))
        bulk: list[Transaction] = []
        for mi, (year, month) in enumerate(months):
            growth = 1 + mi * 0.012  # gentle upward trend
            season = 1 + 0.15 * (1 if month in (3, 6, 11, 12) else 0)
            self._emit(bulk, company, year, month, INCOME_CATS, Kind.INCOME, growth * season, rng, rates)
            self._emit(bulk, company, year, month, EXPENSE_CATS, Kind.EXPENSE, growth, rng, rates)
        Transaction.objects.bulk_create(bulk)

        self._balance_sheets(company)
        self.stdout.write(self.style.SUCCESS(
            f"Seeded {Transaction.objects.filter(company=company).count()} transactions, "
            f"{BalanceItem.objects.filter(company=company).count()} balance items."
        ))

    @staticmethod
    def _month_range(start: date, end: date) -> list[tuple[int, int]]:
        out = []
        y, m = start.year, start.month
        while (y, m) <= (end.year, end.month):
            out.append((y, m))
            m += 1
            if m > 12:
                m, y = 1, y + 1
        return out

    @staticmethod
    def _emit(bulk, company, year, month, cats, kind, factor, rng, rates):
        last_day = calendar.monthrange(year, month)[1]
        for cat, section, base, count, currencies in cats:
            for _ in range(count):
                cur = rng.choice(currencies)
                amount = Decimal(str(round(base / count * factor * rng.uniform(0.78, 1.24), 2)))
                if cur != "USD":  # express foreign amounts in their own currency
                    amount = (amount / rates[cur]).quantize(Decimal("0.01"))
                day = rng.randint(1, last_day)
                desc = f"{cat} {'invoice' if kind == Kind.INCOME else 'payment'} #{rng.randint(1000, 9999)}"
                bulk.append(Transaction(
                    company=company, date=date(year, month, day), description=desc,
                    counterparty=f"{'Client' if kind == Kind.INCOME else 'Vendor'} {rng.randint(1, 60)}",
                    kind=kind, category=cat, cash_flow_section=section, currency=cur,
                    amount=amount, amount_base=to_base(amount, cur, rates), source=Source.SEED,
                    auto_categorized=False,
                ))

    @staticmethod
    def _balance_sheets(company):
        BalanceItem.objects.filter(company=company).delete()
        snapshots = {
            date(2025, 12, 31): {
                "asset": [("Cash & equivalents", "Current", 168000), ("Accounts receivable", "Current", 94000),
                          ("Inventory", "Current", 61000), ("Property & equipment", "Non-current", 245000)],
                "liability": [("Accounts payable", "Current", 72000), ("Short-term debt", "Current", 40000),
                              ("Long-term debt", "Non-current", 150000)],
                "equity": [("Share capital", "", 200000), ("Retained earnings", "", 106000)],
            },
            date(2026, 6, 30): {
                "asset": [("Cash & equivalents", "Current", 214000), ("Accounts receivable", "Current", 108000),
                          ("Inventory", "Current", 67000), ("Property & equipment", "Non-current", 262000)],
                "liability": [("Accounts payable", "Current", 81000), ("Short-term debt", "Current", 38000),
                              ("Long-term debt", "Non-current", 140000)],
                "equity": [("Share capital", "", 200000), ("Retained earnings", "", 192000)],
            },
        }
        for as_of, sections in snapshots.items():
            for section, items in sections.items():
                for name, sub, amount in items:
                    BalanceItem.objects.create(
                        company=company, as_of=as_of, section=section, subsection=sub,
                        name=name, currency="USD", amount=Decimal(str(amount)), amount_base=Decimal(str(amount)),
                    )
