"""HTTP views for FinanceReport Auto."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from reports.forms import CompanyForm, ManualTransactionForm, UploadForm
from reports.models import (
    AppLog, CategoryRule, Company, CurrencyRate, Kind, ReportRun, Source, TaxProfile, Transaction,
)
from reports.services import finance, logger
from reports.services import period as period_mod
from reports.services import tax as tax_mod
from reports.services.categorize import categorize
from reports.services.currency import symbol_for, to_base
from reports.services.ingest import ingest_dataframe, read_spreadsheet
from reports.services.report_excel import build_excel
from reports.services.report_pdf import build_pdf


def _company() -> Company | None:
    return Company.objects.first()


def _available_years(company: Company) -> list[int]:
    years = sorted({d.year for d in Transaction.objects.filter(company=company).dates("date", "year")})
    return years or [date.today().year]


def _resolve_period(request, company: Company) -> period_mod.Period:
    years = _available_years(company)
    kind = request.GET.get("kind", "monthly")
    try:
        year = int(request.GET.get("year", years[-1]))
    except (TypeError, ValueError):
        year = years[-1]
    try:
        index = int(request.GET.get("index", 0))
    except (TypeError, ValueError):
        index = 0
    if kind != "yearly" and index == 0:
        last = Transaction.objects.filter(company=company, date__year=year).order_by("-date").first()
        if kind == "monthly":
            index = last.date.month if last else date.today().month
        else:
            index = ((last.date.month - 1) // 3 + 1) if last else 1
    return period_mod.parse(kind, year, index)


def _period_options(company: Company, kind: str) -> list[dict]:
    periods = period_mod.enumerate_for(kind, _available_years(company))
    return [{"index": p.index, "year": p.year, "label": p.label} for p in periods]


def _period_context(request, company: Company) -> dict:
    period = _resolve_period(request, company)
    return {
        "period": period,
        "period_kinds": period_mod.KINDS,
        "period_options": _period_options(company, period.kind),
        "selected_year": period.year,
    }


def _no_company(request):
    return render(request, "reports/empty.html", {"reason": "no_company"})


def dashboard(request):
    company = _company()
    if not company:
        return _no_company(request)
    pctx = _period_context(request, company)
    report = finance.compute_report(company, pctx["period"])

    charts = {
        "symbol": symbol_for(company.base_currency),
        "trend": {
            "labels": [t["label"] for t in report.trend],
            "income": [t["income"] for t in report.trend],
            "expense": [t["expense"] for t in report.trend],
            "net": [t["net"] for t in report.trend],
        },
        "income_mix": {
            "labels": [i["category"] for i in report.statement["income"]],
            "values": [i["amount"] for i in report.statement["income"]],
        },
        "expense_mix": {
            "labels": [e["category"] for e in report.statement["expense"]],
            "values": [e["amount"] for e in report.statement["expense"]],
        },
        "cash": {
            "labels": ["Operating", "Investing", "Financing"],
            "values": [report.cash["operating"], report.cash["investing"], report.cash["financing"]],
        },
    }
    ctx = {
        "report": report, "charts": charts,
        "currency_symbol": symbol_for(company.base_currency), **pctx, "active": "dashboard",
    }
    return render(request, "reports/dashboard.html", ctx)


def transactions(request):
    company = _company()
    if not company:
        return _no_company(request)
    if request.method == "POST":
        return _add_transaction(request, company)

    pctx = _period_context(request, company)
    start, end = pctx["period"].bounds
    qs = Transaction.objects.filter(company=company, date__gte=start, date__lte=end)

    kind = request.GET.get("k", "")
    if kind in (Kind.INCOME, Kind.EXPENSE):
        qs = qs.filter(kind=kind)
    search = request.GET.get("q", "").strip()
    if search:
        qs = qs.filter(description__icontains=search)
    category = request.GET.get("cat", "").strip()
    if category:
        qs = qs.filter(category=category)

    paginator = Paginator(qs, 25)
    page = paginator.get_page(request.GET.get("page"))
    categories = sorted({t.category for t in Transaction.objects.filter(company=company).only("category")})
    ctx = {
        "page": page, "form": ManualTransactionForm(initial={"date": date.today(), "currency": company.base_currency}),
        "currency_symbol": symbol_for(company.base_currency), "categories": categories,
        "filter_kind": kind, "search": search, "filter_cat": category, **pctx, "active": "transactions",
    }
    return render(request, "reports/transactions.html", ctx)


def _add_transaction(request, company: Company):
    form = ManualTransactionForm(request.POST)
    if form.is_valid():
        tx: Transaction = form.save(commit=False)
        tx.company = company
        tx.currency = (tx.currency or company.base_currency).upper()[:3]
        if not tx.category:
            cat = categorize(tx.description, tx.amount, hint_kind=tx.kind)
            tx.category = cat.category
            tx.cash_flow_section = cat.cash_flow_section
            tx.auto_categorized = True
        tx.amount = abs(tx.amount)
        tx.amount_base = to_base(tx.amount, tx.currency)
        tx.source = Source.MANUAL
        tx.save()
        logger.info("transactions", f"Manual {tx.kind} added: {tx.description} {tx.amount} {tx.currency}")
        messages.success(request, "Transaction recorded.")
    else:
        messages.error(request, "Please fix the errors in the form.")
    return redirect(f"{request.path}?{request.POST.get('return_qs', '')}")


@require_POST
def delete_transaction(request, pk: int):
    company = _company()
    tx = get_object_or_404(Transaction, pk=pk, company=company)
    tx.delete()
    logger.warn("transactions", f"Deleted transaction #{pk}")
    messages.success(request, "Transaction deleted.")
    return redirect(request.META.get("HTTP_REFERER", "transactions"))


def upload(request):
    company = _company()
    if not company:
        return _no_company(request)
    result = None
    if request.method == "POST":
        form = UploadForm(request.POST, request.FILES)
        if form.is_valid():
            f = form.cleaned_data["file"]
            try:
                df = read_spreadsheet(f, f.name)
                result = ingest_dataframe(company, df)
                if result.created:
                    messages.success(request, f"Imported {result.created} transactions ({result.auto_categorized} auto-categorized).")
                if result.errors:
                    messages.warning(request, f"{len(result.errors)} rows had issues.")
                if not result.created and not result.errors:
                    messages.info(request, "No rows were imported.")
            except Exception as exc:  # noqa: BLE001 - surface parse failures to the user
                logger.error("ingest", f"Upload failed: {exc}")
                messages.error(request, f"Could not read the spreadsheet: {exc}")
    else:
        form = UploadForm()
    return render(request, "reports/upload.html", {"form": form, "result": result, "active": "upload"})


def reports_view(request):
    company = _company()
    if not company:
        return _no_company(request)
    pctx = _period_context(request, company)
    report = finance.compute_report(company, pctx["period"])
    runs = ReportRun.objects.filter(company=company)[:15]
    ctx = {
        "report": report, "runs": runs, "currency_symbol": symbol_for(company.base_currency),
        **pctx, "active": "reports",
    }
    return render(request, "reports/reports.html", ctx)


def _build_and_record(request, company: Company, fmt: str) -> HttpResponse:
    period = _resolve_period(request, company)
    report = finance.compute_report(company, period)
    ReportRun.objects.create(
        company=company, title=f"{company.name} — {period.label}", period_kind=period.kind,
        period_label=period.label, fmt=fmt, net_profit_base=Decimal(str(report.net_after_tax)),
    )
    logger.info("export", f"Generated {fmt.upper()} report for {period.label}")
    safe = period.label.replace(" ", "-")
    if fmt == ReportRun.Format.PDF:
        data = build_pdf(report)
        resp = HttpResponse(data, content_type="application/pdf")
        resp["Content-Disposition"] = f'attachment; filename="report-{safe}.pdf"'
        return resp
    data = build_excel(report)
    resp = HttpResponse(data, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="report-{safe}.xlsx"'
    return resp


def export_pdf(request):
    company = _company()
    if not company:
        return _no_company(request)
    return _build_and_record(request, company, ReportRun.Format.PDF)


def export_excel(request):
    company = _company()
    if not company:
        return _no_company(request)
    return _build_and_record(request, company, ReportRun.Format.EXCEL)


def tax_view(request):
    company = _company()
    result = None
    if request.method == "POST":
        try:
            taxable = float(request.POST.get("taxable", 0))
        except ValueError:
            taxable = 0.0
        method = request.POST.get("method", TaxProfile.Method.FLAT)
        if method == TaxProfile.Method.PROGRESSIVE:
            profile = TaxProfile.objects.filter(method=TaxProfile.Method.PROGRESSIVE).first()
            brackets = profile.brackets if profile else []
            result = tax_mod.calculate(taxable, method, brackets=brackets)
        else:
            try:
                rate = float(request.POST.get("rate", 20))
            except ValueError:
                rate = 20.0
            result = tax_mod.calculate(taxable, TaxProfile.Method.FLAT, flat_rate=rate)
        logger.info("tax", f"Tax calculated on {taxable:.2f} → {result['amount']:.2f}")

    period_report = None
    pctx = {}
    if company:
        pctx = _period_context(request, company)
        period_report = finance.compute_report(company, pctx["period"])
    ctx = {
        "result": result, "profiles": TaxProfile.objects.all(), "report": period_report,
        "currency_symbol": symbol_for(company.base_currency) if company else "$", **pctx, "active": "tax",
    }
    return render(request, "reports/tax.html", ctx)


def settings_view(request):
    company = _company()
    if request.method == "POST" and "save_company" in request.POST:
        form = CompanyForm(request.POST, request.FILES, instance=company)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.base_currency = obj.base_currency.upper()[:3]
            obj.save()
            logger.info("settings", "Company profile updated")
            messages.success(request, "Company profile saved.")
            return redirect("settings")
        messages.error(request, "Please fix the errors.")
    else:
        form = CompanyForm(instance=company)

    if request.method == "POST" and "save_rate" in request.POST:
        code = request.POST.get("code", "").upper()[:3]
        try:
            rate = Decimal(request.POST.get("rate", "1"))
            CurrencyRate.objects.update_or_create(
                code=code, defaults={"rate_to_base": rate, "symbol": request.POST.get("symbol", "$")[:4]}
            )
            logger.info("settings", f"Currency {code} rate set to {rate}")
            messages.success(request, f"Currency {code} updated.")
        except Exception:
            messages.error(request, "Invalid currency rate.")
        return redirect("settings")

    ctx = {
        "form": form, "rates": CurrencyRate.objects.all(), "profiles": TaxProfile.objects.all(),
        "rules": CategoryRule.objects.all(), "active": "settings",
    }
    return render(request, "reports/settings.html", ctx)


def logs_view(request):
    return render(request, "reports/logs.html", {"active": "logs"})


def logs_feed(request):
    level = request.GET.get("level", "all")
    qs = AppLog.objects.all()
    if level != "all":
        qs = qs.filter(level=level)
    rows = list(qs[:150].values("id", "level", "source", "message", "created_at"))
    for r in rows:
        r["created_at"] = r["created_at"].strftime("%H:%M:%S")
    return JsonResponse({"logs": rows})
