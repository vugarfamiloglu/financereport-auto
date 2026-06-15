"""Inject shared chrome (company, nav, currency symbol) into every template."""

from __future__ import annotations

from reports.models import Company, CurrencyRate

NAV = [
    {"slug": "dashboard", "label": "Dashboard", "icon": "gauge"},
    {"slug": "transactions", "label": "Transactions", "icon": "ledger"},
    {"slug": "upload", "label": "Import", "icon": "upload"},
    {"slug": "reports", "label": "Reports", "icon": "doc"},
    {"slug": "tax", "label": "Tax", "icon": "calc"},
    {"slug": "settings", "label": "Settings", "icon": "gear"},
    {"slug": "logs", "label": "Logs", "icon": "terminal"},
]


def app_chrome(request) -> dict:
    company = Company.objects.first()
    symbol = "$"
    if company:
        row = CurrencyRate.objects.filter(code=company.base_currency).first()
        symbol = row.symbol if row else "$"
    return {
        "company": company,
        "base_currency": company.base_currency if company else "USD",
        "currency_symbol": symbol,
        "nav_items": NAV,
    }
