"""Database page endpoints. Table names and queries are for administrators only."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import add_days, cint, nowdate

from business_radar.constants import ROLE_ADMINISTRATOR
from business_radar.database import scanner

TOP_TABLES = 12
HISTORY_DAYS = 90


def _only_admins() -> None:
	if frappe.session.user != "Administrator" and not {ROLE_ADMINISTRATOR, "System Manager"} & set(frappe.get_roles()):
		frappe.throw(_("Only administrators can see database figures."), frappe.PermissionError)


def _history(doctype: str) -> list[dict]:
	return frappe.get_all(
		scanner.SNAPSHOT,
		filters={"ref_doctype": doctype, "snapshot_date": [">=", add_days(nowdate(), -HISTORY_DAYS)]},
		fields=["snapshot_date as date", "total_mb as mb", "row_count as row_count"],
		order_by="snapshot_date asc",
		limit=0,
	)


@frappe.whitelist()
def get_dashboard():
	_only_admins()
	scanner.save_slow_queries()
	stats = scanner.table_stats()
	tracked = frappe.get_all(
		scanner.TRACKED,
		fields=["name", "enabled", "record_count", "size_mb", "last_scanned_on", "track_records", "track_size", "track_growth"],
		order_by="size_mb desc",
		limit=0,
	)
	for row in tracked:
		row.history = _history(row.name)
		row.growth = scanner.growth(row.name)
	tracked_names = {row.name for row in tracked}

	issues = frappe.get_all(
		scanner.ISSUE,
		filters={"status": "Open"},
		fields=["name", "issue_type", "severity", "ref_doctype", "details", "suggestion", "query_text",
			"source", "occurrences", "last_seen"],
		order_by="last_seen desc",
		limit=200,
	)
	rank = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
	issues.sort(key=lambda item: rank.get(item.severity, 4))
	by_type: dict[str, int] = {}
	for issue in issues:
		by_type[issue.issue_type] = by_type.get(issue.issue_type, 0) + 1

	settings = frappe.get_cached_doc("Business Radar Settings")
	return {
		"totals": {
			"total_mb": sum(item["total_mb"] for item in stats),
			"data_mb": sum(item["data_mb"] for item in stats),
			"index_mb": sum(item["index_mb"] for item in stats),
			"tables": len(stats),
			"open_issues": len(issues),
			"slow_queries": by_type.get("Slow Query", 0),
		},
		"top_tables": [{**item, "tracked": item["doctype"] in tracked_names} for item in stats[:TOP_TABLES]],
		"history": _history(scanner.WHOLE_DATABASE),
		"tracked": tracked,
		"issues": issues[:50],
		"by_type": by_type,
		"recording": int(settings.record_slow_queries or 0),
		"slow_query_ms": int(settings.slow_query_ms or 1000),
	}


@frappe.whitelist(methods=["POST"])
def scan_now():
	_only_admins()
	return scanner.scan()


@frappe.whitelist()
def candidates():
	"""DocTypes that can still be added to tracking, largest first."""
	_only_admins()
	tracked = set(frappe.get_all(scanner.TRACKED, pluck="name", limit=0))
	apps = dict(frappe.get_all("Module Def", fields=["name", "app_name"], as_list=True, limit=0))
	stats = {item["doctype"]: item for item in scanner.table_stats() if item["doctype"]}
	rows = [
		{
			"name": row.name,
			"module": row.module,
			"app": apps.get(row.module) or "custom",
			"child": row.istable,
			"mb": stats[row.name]["total_mb"],
			"row_count": stats[row.name]["rows"],
		}
		for row in frappe.get_all(
			"DocType", filters={"issingle": 0, "is_virtual": 0}, fields=["name", "module", "istable"], limit=0
		)
		if row.name in stats and row.name not in tracked
	]
	return sorted(rows, key=lambda row: (-row["mb"], row["name"]))


@frappe.whitelist(methods=["POST"])
def track(doctypes, track_records=1, track_size=1, track_growth=1):
	_only_admins()
	options = {"track_records": cint(track_records), "track_size": cint(track_size), "track_growth": cint(track_growth)}
	added = 0
	# Read the table sizes once for the whole batch.
	frappe.flags.br_table_stats = scanner.table_stats()
	try:
		for doctype in frappe.parse_json(doctypes):
			if frappe.db.exists(scanner.TRACKED, doctype) or not frappe.db.exists("DocType", doctype):
				continue
			frappe.get_doc({"doctype": scanner.TRACKED, "ref_doctype": doctype, "enabled": 1, **options}).insert()
			added += 1
	finally:
		frappe.flags.br_table_stats = None
	return {"added": added}


@frappe.whitelist(methods=["POST"])
def set_issue_status(name: str, status: str):
	_only_admins()
	if status not in ("Resolved", "Ignored"):
		frappe.throw(_("Unknown status."))
	doc = frappe.get_doc(scanner.ISSUE, name)
	doc.status = status
	doc.save()
	return {"status": status}
