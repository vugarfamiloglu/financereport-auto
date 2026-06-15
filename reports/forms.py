"""Forms for upload, manual entry and company settings."""

from __future__ import annotations

from django import forms

from reports.models import Company, Transaction

ALLOWED_EXTENSIONS = (".xlsx", ".xls", ".csv")


class UploadForm(forms.Form):
    file = forms.FileField(label="Spreadsheet (.xlsx / .csv)")

    def clean_file(self):
        f = self.cleaned_data["file"]
        if not f.name.lower().endswith(ALLOWED_EXTENSIONS):
            raise forms.ValidationError("Upload an .xlsx, .xls or .csv file.")
        if f.size > 15 * 1024 * 1024:
            raise forms.ValidationError("File too large (15 MB max).")
        return f


class ManualTransactionForm(forms.ModelForm):
    class Meta:
        model = Transaction
        fields = ["date", "description", "counterparty", "kind", "category",
                  "cash_flow_section", "currency", "amount"]
        widgets = {
            "date": forms.DateInput(attrs={"type": "date", "class": "input"}),
            "description": forms.TextInput(attrs={"class": "input", "placeholder": "e.g. Product sales invoice"}),
            "counterparty": forms.TextInput(attrs={"class": "input", "placeholder": "Client / vendor"}),
            "kind": forms.Select(attrs={"class": "input"}),
            "category": forms.TextInput(attrs={"class": "input", "placeholder": "Leave blank to auto-categorize"}),
            "cash_flow_section": forms.Select(attrs={"class": "input"}),
            "currency": forms.TextInput(attrs={"class": "input", "maxlength": 3}),
            "amount": forms.NumberInput(attrs={"class": "input", "step": "0.01"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].required = False


class CompanyForm(forms.ModelForm):
    class Meta:
        model = Company
        fields = ["name", "legal_name", "tax_id", "address", "base_currency",
                  "logo", "signature", "signatory_name", "signatory_title"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "input"}),
            "legal_name": forms.TextInput(attrs={"class": "input"}),
            "tax_id": forms.TextInput(attrs={"class": "input"}),
            "address": forms.TextInput(attrs={"class": "input"}),
            "base_currency": forms.TextInput(attrs={"class": "input", "maxlength": 3}),
            "signatory_name": forms.TextInput(attrs={"class": "input"}),
            "signatory_title": forms.TextInput(attrs={"class": "input"}),
        }
