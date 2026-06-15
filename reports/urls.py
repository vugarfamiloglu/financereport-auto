from django.urls import path

from reports import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("transactions/", views.transactions, name="transactions"),
    path("transactions/<int:pk>/delete/", views.delete_transaction, name="delete_transaction"),
    path("import/", views.upload, name="upload"),
    path("reports/", views.reports_view, name="reports"),
    path("reports/export/pdf/", views.export_pdf, name="export_pdf"),
    path("reports/export/excel/", views.export_excel, name="export_excel"),
    path("tax/", views.tax_view, name="tax"),
    path("settings/", views.settings_view, name="settings"),
    path("logs/", views.logs_view, name="logs"),
    path("logs/feed/", views.logs_feed, name="logs_feed"),
]
