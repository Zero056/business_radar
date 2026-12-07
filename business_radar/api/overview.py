"""Data for the Radar Overview page, filtered to what the caller may see."""

from __future__ import annotations

import frappe
from frappe.utils import add_days, getdate, nowdate

from business_radar.analytics.kpi.service import compute_kpis
from business_radar.api.alerts import ALERT, list_alerts
from business_radar.monitoring.alerts import OPEN_STATUSES

KPI_PERIOD_DAYS = 30
TREND_DAYS = 30


@frappe.whitelist()
def get_overview(company: str | None = None):
	frappe.has_permission(ALERT, "read", throw=True)
	companies = frappe.get_list("Company", pluck="name", limit_page_length=0)
	if company:
		frappe.has_permission("Company", "read", company, throw=True)
	else:
		default = frappe.defaults.get_user_default("Company")
		company = default if default in companies else (companies[0] if companies else None)

	filters = {"status": ["in", list(OPEN_STATUSES)]}
	if company:
		filters["company"] = company

	def count_by(field):
		rows = frappe.get_list(
			ALERT, filters=filters, fields=[field, "count(name) as total"], group_by=field, order_by=None
		)
		return {row[field]: row.total for row in rows}

	end = getdate(nowdate())
	start = getdate(add_days(end, 1 - KPI_PERIOD_DAYS))
	last_run = frappe.db.get_value(
		"Business Radar Detection Run",
		{"status": "Success", **({"company": company} if company else {})},
		"max(ended_at)",
	)
	scope = {"company": company} if company else {}
	return {
		"trend": _trend(scope, end),
		"ages": _ages(filters, end),
		"mine": _count({**filters, "assigned_to": frappe.session.user}),
		"unassigned": _count({**filters, "assigned_to": ["is", "not set"]}),
		"company": company,
		"currency": company and frappe.get_cached_value("Company", company, "default_currency"),
		"by_severity": count_by("severity"),
		"by_category": count_by("category"),
		"top_alerts": list_alerts(company=company, status="Open", page_length=5)["rows"],
		"kpis": compute_kpis(company, start, end) if company else [],
		"period": {"start": start, "end": end},
		"last_run_on": last_run,
		"monitoring_enabled": int(frappe.db.get_single_value("Business Radar Settings", "monitoring_enabled") or 0),
	}


def _count(filters: dict) -> int:
	return frappe.get_list(ALERT, filters=filters, fields=["count(name) as total"], order_by=None)[0].total


def _trend(scope: dict, end) -> list[dict]:
	"""Alerts opened and closed on each of the last days. A reopened alert counts as opened again."""
	start = getdate(add_days(end, 1 - TREND_DAYS))
	days = {str(add_days(start, index)): {"opened": 0, "closed": 0} for index in range(TREND_DAYS)}
	for field, key in (("detected_on", "opened"), ("closed_on", "closed")):
		for value in frappe.get_list(
			ALERT, filters={**scope, field: [">=", start]}, pluck=field, limit_page_length=0
		):
			day = str(getdate(value))
			if day in days:
				days[day][key] += 1
	return [{"date": day, **counts} for day, counts in days.items()]


def _ages(filters: dict, end) -> list[dict]:
	"""How long the open alerts have been waiting."""
	buckets = [[1, "Under 2 days", 0], [7, "2 to 7 days", 0], [30, "8 to 30 days", 0], [None, "Over 30 days", 0]]
	for value in frappe.get_list(ALERT, filters=filters, pluck="detected_on", limit_page_length=0):
		age = (end - getdate(value)).days
		next(bucket for bucket in buckets if bucket[0] is None or age <= bucket[0])[2] += 1
	return [{"label": label, "count": count} for _limit, label, count in buckets]
