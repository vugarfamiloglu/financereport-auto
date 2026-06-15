from django.contrib import admin

from reports.models import (
    AppLog, BalanceItem, CategoryRule, Company, CurrencyRate, ReportRun, TaxProfile, Transaction,
)


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ("date", "description", "kind", "category", "currency", "amount", "amount_base")
    list_filter = ("kind", "category", "cash_flow_section", "currency", "source")
    search_fields = ("description", "counterparty")
    date_hierarchy = "date"


@admin.register(BalanceItem)
class BalanceItemAdmin(admin.ModelAdmin):
    list_display = ("as_of", "section", "name", "amount_base")
    list_filter = ("section", "as_of")


@admin.register(CategoryRule)
class CategoryRuleAdmin(admin.ModelAdmin):
    list_display = ("keyword", "kind", "category", "cash_flow_section", "priority")
    list_editable = ("priority",)


admin.site.register(Company)
admin.site.register(CurrencyRate)
admin.site.register(TaxProfile)
admin.site.register(ReportRun)
admin.site.register(AppLog)
