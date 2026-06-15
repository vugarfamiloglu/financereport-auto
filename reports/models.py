"""Domain models for FinanceReport Auto."""

from __future__ import annotations

from decimal import Decimal

from django.db import models


class Kind(models.TextChoices):
    INCOME = "income", "Income"
    EXPENSE = "expense", "Expense"


class CashFlowSection(models.TextChoices):
    OPERATING = "operating", "Operating"
    INVESTING = "investing", "Investing"
    FINANCING = "financing", "Financing"


class BalanceSection(models.TextChoices):
    ASSET = "asset", "Asset"
    LIABILITY = "liability", "Liability"
    EQUITY = "equity", "Equity"


class Source(models.TextChoices):
    MANUAL = "manual", "Manual"
    IMPORT = "import", "Import"
    SEED = "seed", "Seed"


class Company(models.Model):
    name = models.CharField(max_length=160)
    legal_name = models.CharField(max_length=200, blank=True)
    tax_id = models.CharField(max_length=60, blank=True)
    address = models.CharField(max_length=240, blank=True)
    base_currency = models.CharField(max_length=3, default="USD")
    logo = models.ImageField(upload_to="brand/", blank=True, null=True)
    signature = models.ImageField(upload_to="brand/", blank=True, null=True)
    signatory_name = models.CharField(max_length=120, blank=True)
    signatory_title = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "companies"

    def __str__(self) -> str:
        return self.name


class CurrencyRate(models.Model):
    """One unit of ``code`` equals ``rate_to_base`` units of the base currency."""

    code = models.CharField(max_length=3, unique=True)
    symbol = models.CharField(max_length=4, default="$")
    rate_to_base = models.DecimalField(max_digits=18, decimal_places=8, default=Decimal("1"))
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"{self.code} ({self.rate_to_base})"


class CategoryRule(models.Model):
    """Keyword rule used by the smart categorizer; first match by priority wins."""

    keyword = models.CharField(max_length=80)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    category = models.CharField(max_length=60)
    cash_flow_section = models.CharField(
        max_length=12, choices=CashFlowSection.choices, default=CashFlowSection.OPERATING
    )
    priority = models.IntegerField(default=100)

    class Meta:
        ordering = ["priority", "keyword"]

    def __str__(self) -> str:
        return f"{self.keyword} → {self.category}"


class TaxProfile(models.Model):
    class Method(models.TextChoices):
        FLAT = "flat", "Flat rate"
        PROGRESSIVE = "progressive", "Progressive brackets"

    name = models.CharField(max_length=80)
    method = models.CharField(max_length=12, choices=Method.choices, default=Method.FLAT)
    flat_rate = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("20"))
    # Progressive brackets: list of {"upto": number|null, "rate": number}
    brackets = models.JSONField(default=list, blank=True)
    vat_rate = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("18"))
    is_default = models.BooleanField(default=False)

    def __str__(self) -> str:
        return self.name


class Transaction(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="transactions")
    date = models.DateField()
    description = models.CharField(max_length=240)
    counterparty = models.CharField(max_length=160, blank=True)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    category = models.CharField(max_length=60)
    cash_flow_section = models.CharField(
        max_length=12, choices=CashFlowSection.choices, default=CashFlowSection.OPERATING
    )
    currency = models.CharField(max_length=3, default="USD")
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    amount_base = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0"))
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.MANUAL)
    auto_categorized = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-id"]
        indexes = [
            models.Index(fields=["company", "date"]),
            models.Index(fields=["kind", "category"]),
        ]

    def __str__(self) -> str:
        return f"{self.date} {self.description} {self.amount}"


class BalanceItem(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="balance_items")
    as_of = models.DateField()
    section = models.CharField(max_length=12, choices=BalanceSection.choices)
    subsection = models.CharField(max_length=60, blank=True)
    name = models.CharField(max_length=120)
    currency = models.CharField(max_length=3, default="USD")
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    amount_base = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0"))

    class Meta:
        ordering = ["as_of", "section", "subsection"]

    def __str__(self) -> str:
        return f"{self.section}:{self.name} {self.amount}"


class ReportRun(models.Model):
    class Period(models.TextChoices):
        MONTHLY = "monthly", "Monthly"
        QUARTERLY = "quarterly", "Quarterly"
        YEARLY = "yearly", "Yearly"

    class Format(models.TextChoices):
        PDF = "pdf", "PDF"
        EXCEL = "excel", "Excel"

    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="report_runs")
    title = models.CharField(max_length=160)
    period_kind = models.CharField(max_length=12, choices=Period.choices)
    period_label = models.CharField(max_length=40)
    fmt = models.CharField(max_length=8, choices=Format.choices)
    net_profit_base = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0"))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.title} [{self.fmt}]"


class AppLog(models.Model):
    class Level(models.TextChoices):
        DEBUG = "debug", "Debug"
        INFO = "info", "Info"
        WARN = "warn", "Warn"
        ERROR = "error", "Error"

    level = models.CharField(max_length=8, choices=Level.choices, default=Level.INFO)
    source = models.CharField(max_length=40, default="app")
    message = models.CharField(max_length=400)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self) -> str:
        return f"[{self.level}] {self.message}"
