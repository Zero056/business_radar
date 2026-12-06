"""Helpers shared by the built-in rules."""

from __future__ import annotations

import frappe
from frappe.utils import date_diff, fmt_money

from business_radar.monitoring.severity import severity_for


def band_severity(ctx, value: float) -> str | None:
	return severity_for(value, ctx.severity_bands, ctx.band_direction)


def days_between(earlier, later) -> int:
	return date_diff(later, earlier)


def money(amount: float) -> str:
	return fmt_money(amount, currency=getattr(frappe.local, "br_currency", None))


def evidence_row(
	order, label, value, source_doctype=None, source_name=None, source_field=None, calculation=None, as_of=None
) -> dict:
	return {
		"evidence_order": order,
		"fact_label": label,
		"fact_value": None if value is None else str(value),
		"source_doctype": source_doctype,
		"source_name": source_name,
		"source_field": source_field,
		"calculation": calculation,
		"as_of": as_of,
	}
