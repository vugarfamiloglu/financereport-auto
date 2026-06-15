"""Financial calculations powered by pandas.

Transactions are loaded into a DataFrame and rolled up into the standard
statements: income statement, expense breakdown, cash-flow statement, a monthly
trend series, and (from balance items) the balance sheet. ``compute_report``
orchestrates everything for one period and folds in the tax calculation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import pandas as pd

from reports.models import BalanceItem, Company, Transaction
from reports.services import period as period_mod
from reports.services import tax as tax_mod
from reports.services.period import Period

R2 = 2


def _round(x: float) -> float:
    return round(float(x or 0), R2)


def load_frame(company: Company, start: date, end: date) -> pd.DataFrame:
    rows = list(
        Transaction.objects.filter(company=company, date__gte=start, date__lte=end).values(
            "date", "kind", "category", "cash_flow_section", "amount_base", "currency", "amount", "description"
        )
    )
    if not rows:
        return pd.DataFrame(columns=["date", "kind", "category", "cash_flow_section", "amount_base", "currency", "amount", "description"])
    df = pd.DataFrame(rows)
    df["amount_base"] = df["amount_base"].astype(float)
    df["date"] = pd.to_datetime(df["date"])
    return df


def _by_category(df: pd.DataFrame, kind: str) -> list[dict]:
    sub = df[df["kind"] == kind]
    if sub.empty:
        return []
    grouped = sub.groupby("category")["amount_base"].sum().sort_values(ascending=False)
    return [{"category": cat, "amount": _round(val)} for cat, val in grouped.items()]


def income_statement(df: pd.DataFrame) -> dict:
    income = _by_category(df, "income")
    expense = _by_category(df, "expense")
    total_income = _round(sum(i["amount"] for i in income))
    total_expense = _round(sum(e["amount"] for e in expense))
    net = _round(total_income - total_expense)
    return {
        "income": income,
        "expense": expense,
        "total_income": total_income,
        "total_expense": total_expense,
        "net_before_tax": net,
        "net_margin": _round((net / total_income * 100) if total_income else 0),
    }


def cash_flow(df: pd.DataFrame) -> dict:
    sections = {"operating": 0.0, "investing": 0.0, "financing": 0.0}
    if not df.empty:
        signed = df.copy()
        signed["signed"] = signed.apply(
            lambda r: r["amount_base"] if r["kind"] == "income" else -r["amount_base"], axis=1
        )
        for sec, val in signed.groupby("cash_flow_section")["signed"].sum().items():
            sections[sec] = _round(val)
    net_change = _round(sum(sections.values()))
    return {**sections, "net_change": net_change}


def monthly_trend(company: Company, period: Period) -> list[dict]:
    months = period_mod.months_in(period)
    # For a yearly view the period already spans 12 months; for monthly/quarterly
    # we widen to the full year so the trend chart has context.
    if period.kind != "yearly":
        months = period_mod.months_in(Period("yearly", period.year, 0))
    start = months[0][0]
    end_year, end_month = months[-1][0].year, months[-1][0].month
    end = date(end_year, end_month, 28)
    df = load_frame(company, start, date(end_year, end_month, 1).replace(day=28))
    out = []
    for first, label in months:
        if df.empty:
            out.append({"label": label, "income": 0, "expense": 0, "net": 0})
            continue
        mask = (df["date"].dt.year == first.year) & (df["date"].dt.month == first.month)
        sub = df[mask]
        inc = _round(sub[sub["kind"] == "income"]["amount_base"].sum())
        exp = _round(sub[sub["kind"] == "expense"]["amount_base"].sum())
        out.append({"label": label, "income": inc, "expense": exp, "net": _round(inc - exp)})
    return out


def balance_sheet(company: Company, as_of: date) -> dict:
    items = BalanceItem.objects.filter(company=company, as_of__lte=as_of).order_by("-as_of")
    if not items:
        return {"assets": [], "liabilities": [], "equity": [], "total_assets": 0,
                "total_liabilities": 0, "total_equity": 0, "balanced": True, "as_of": None}
    latest = items.first().as_of
    snapshot = BalanceItem.objects.filter(company=company, as_of=latest)

    def section(name: str) -> list[dict]:
        return [
            {"name": b.name, "subsection": b.subsection, "amount": _round(float(b.amount_base))}
            for b in snapshot.filter(section=name)
        ]

    assets = section("asset")
    liabilities = section("liability")
    equity = section("equity")
    ta = _round(sum(a["amount"] for a in assets))
    tl = _round(sum(x["amount"] for x in liabilities))
    te = _round(sum(x["amount"] for x in equity))
    return {
        "assets": assets, "liabilities": liabilities, "equity": equity,
        "total_assets": ta, "total_liabilities": tl, "total_equity": te,
        "balanced": abs(ta - (tl + te)) < 1.0, "as_of": latest,
    }


@dataclass
class Report:
    company: Company
    period: Period
    currency: str
    statement: dict
    cash: dict
    tax: dict
    balance: dict
    trend: list[dict]
    net_after_tax: float = 0.0
    kpis: dict = field(default_factory=dict)


def compute_report(company: Company, period: Period, tax_profile=None) -> Report:
    start, end = period.bounds
    df = load_frame(company, start, end)
    statement = income_statement(df)
    cash = cash_flow(df)
    tax = tax_mod.compute(statement["net_before_tax"], tax_profile, total_income=statement["total_income"])
    net_after_tax = _round(statement["net_before_tax"] - tax["amount"])
    balance = balance_sheet(company, end)
    trend = monthly_trend(company, period)

    kpis = {
        "total_income": statement["total_income"],
        "total_expense": statement["total_expense"],
        "net_before_tax": statement["net_before_tax"],
        "net_after_tax": net_after_tax,
        "tax": tax["amount"],
        "net_margin": statement["net_margin"],
        "cash_net_change": cash["net_change"],
        "transactions": int(len(df)),
    }
    return Report(
        company=company, period=period, currency=company.base_currency, statement=statement,
        cash=cash, tax=tax, balance=balance, trend=trend, net_after_tax=net_after_tax, kpis=kpis,
    )
