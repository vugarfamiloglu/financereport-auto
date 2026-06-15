"""Template filters for money / percentage formatting."""

from __future__ import annotations

from django import template

register = template.Library()


@register.filter
def money(value, symbol="$") -> str:
    try:
        value = float(value or 0)
    except (TypeError, ValueError):
        return f"{symbol}0.00"
    sign = "-" if value < 0 else ""
    return f"{sign}{symbol}{abs(value):,.2f}"


@register.filter
def money0(value, symbol="$") -> str:
    try:
        value = float(value or 0)
    except (TypeError, ValueError):
        return f"{symbol}0"
    sign = "-" if value < 0 else ""
    return f"{sign}{symbol}{abs(value):,.0f}"


@register.filter
def pct(value, digits=1) -> str:
    try:
        return f"{float(value or 0):.{int(digits)}f}%"
    except (TypeError, ValueError):
        return "0%"


@register.filter
def signclass(value) -> str:
    try:
        v = float(value or 0)
    except (TypeError, ValueError):
        return "zero"
    return "pos" if v > 0 else "neg" if v < 0 else "zero"
