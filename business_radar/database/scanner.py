"""Table sizes, daily snapshots and database issues. Reads only; never alters tables."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, now_datetime, nowdate

from business_radar.database import recorder
from business_radar.database.queries import fingerprint, severity_for_duration, suggestion_for

TRACKED = "Business Radar Tracked DocType"
SNAPSHOT = "Business Radar Size Snapshot"
ISSUE = "Business Radar Database Issue"
WHOLE_DATABASE = "__database__"
EXACT_COUNT_LIMIT = 1_000_000
RECLAIM_MB = 100
GROWTH_WINDOW_DAYS = 7
SNAPSHOT_KEEP_DAYS = 365
MB = 1024 * 1024


def table_stats() -> list[dict]:
	"""Every table of this site, largest first. Row counts are InnoDB estimates."""
	rows = frappe.db.sql(
		"""
		SELECT table_name AS name, ifnull(table_rows, 0) AS row_count,
			ifnull(data_length, 0) AS data_bytes, ifnull(index_length, 0) AS index_bytes,
			ifnull(data_free, 0) AS free_bytes
		FROM information_schema.tables
		WHERE table_schema = DATABASE() AND table_type = 'BASE TABLE'
		""",
		as_dict=True,
	)
	stats = [
		{
			"table": row.name,
			"doctype": row.name[3:] if row.name.startswith("tab") else None,
			"rows": cint(row.row_count),
			"data_mb": flt(row.data_bytes) / MB,
			"index_mb": flt(row.index_bytes) / MB,
			"total_mb": (flt(row.data_bytes) + flt(row.index_bytes)) / MB,
			"free_mb": flt(row.free_bytes) / MB,
		}
		for row in rows
	]
	return sorted(stats, key=lambda item: item["total_mb"], reverse=True)


def _setting(fieldname: str, default: int) -> int:
	return cint(frappe.db.get_single_value("Business Radar Settings", fieldname)) or default


def _upsert_issue(issue_type, key, severity, details, suggestion, ref_doctype=None, **extra) -> str:
	"""One row per problem. An ignored problem stays ignored; a resolved one reopens."""
	mark = fingerprint(f"{issue_type}|{key}")
	now = now_datetime()
	name = frappe.db.get_value(ISSUE, {"fingerprint": mark})
	if not name:
		frappe.get_doc(
			{
				"doctype": ISSUE, "issue_type": issue_type, "fingerprint": mark, "severity": severity,
				"status": "Open", "ref_doctype": ref_doctype, "details": details, "suggestion": suggestion,
				"first_seen": now, "last_seen": now, "occurrences": extra.pop("occurrences", 1), **extra,
			}
		).insert(ignore_permissions=True)
		return mark
	doc = frappe.get_doc(ISSUE, name)
	if doc.status == "Resolved":
		doc.status = "Open"
	doc.occurrences = cint(doc.occurrences) + extra.pop("occurrences", 1)
	doc.update({"severity": severity, "details": details, "last_seen": now, **extra})
	doc.save(ignore_permissions=True)
	return mark


def save_slow_queries() -> int:
	grouped: dict[str, dict] = {}
	for entry in recorder.queued_entries():
		group = grouped.setdefault(entry["query"], {**entry, "count": 0})
		group["count"] += 1
		group["ms"] = max(group["ms"], entry["ms"])
	for text, group in grouped.items():
		mark = fingerprint(f"Slow Query|{text}")
		previous = flt(frappe.db.get_value(ISSUE, {"fingerprint": mark}, "duration_ms"))
		worst = max(previous, group["ms"])
		_upsert_issue(
			"Slow Query", text, severity_for_duration(worst),
			_("A query took up to {0} seconds.").format(f"{worst / 1000:.1f}"),
			_(suggestion_for(text)),
			ref_doctype=(group["doctypes"] or [None])[0],
			query_text=text, source=group["source"], duration_ms=worst, occurrences=group["count"],
		)
	return len(grouped)


def _count(doctype: str, estimate: int) -> int:
	# An exact count on a very large table is itself a slow query.
	return estimate if estimate > EXACT_COUNT_LIMIT else frappe.db.count(doctype)


def _snapshot(doctype: str, rows: int, data_mb: float, index_mb: float) -> None:
	today = nowdate()
	key = f"{doctype}|{today}"
	values = {"row_count": rows, "data_mb": round(data_mb, 3), "index_mb": round(index_mb, 3),
		"total_mb": round(data_mb + index_mb, 3)}
	if frappe.db.exists(SNAPSHOT, key):
		frappe.db.set_value(SNAPSHOT, key, values)
		return
	frappe.get_doc(
		{"doctype": SNAPSHOT, "snapshot_key": key, "ref_doctype": doctype, "snapshot_date": today, **values}
	).insert(ignore_permissions=True)


def growth(doctype: str) -> dict | None:
	"""Change between the oldest and newest snapshot of the last week."""
	points = frappe.get_all(
		SNAPSHOT,
		filters={"ref_doctype": doctype, "snapshot_date": [">=", add_days(nowdate(), -GROWTH_WINDOW_DAYS)]},
		fields=["row_count", "total_mb"],
		order_by="snapshot_date asc",
		limit=0,
	)
	if len(points) < 2:
		return None
	first, last = points[0], points[-1]
	percent = lambda a, b: (b - a) / a * 100 if a else 0.0
	return {
		"rows": last.row_count - first.row_count,
		"mb": last.total_mb - first.total_mb,
		"rows_percent": percent(first.row_count, last.row_count),
		"mb_percent": percent(first.total_mb, last.total_mb),
	}


def _measure(row, item) -> int:
	"""Store today's numbers for one tracked DocType. Returns its record count."""
	# Counting is the only costly step, so skip it when records are not tracked.
	records = _count(row.name, item["rows"]) if row.track_records else 0
	_snapshot(row.name, records, item["data_mb"], item["index_mb"])
	frappe.db.set_value(
		TRACKED, row.name,
		{"record_count": records, "size_mb": round(item["total_mb"], 3), "last_scanned_on": now_datetime()},
		update_modified=False,
	)
	return records


def measure(doc) -> None:
	"""Measure one DocType as soon as it is added or changed, so it never shows zeros until a scan."""
	stats = frappe.flags.br_table_stats or table_stats()
	item = next((entry for entry in stats if entry["doctype"] == doc.name), None)
	if not item:
		return
	doc.record_count = _measure(doc, item)
	doc.size_mb = round(item["total_mb"], 3)
	doc.last_scanned_on = now_datetime()


def scan() -> dict:
	save_slow_queries()
	stats = table_stats()
	by_doctype = {item["doctype"]: item for item in stats if item["doctype"]}
	large_mb = _setting("large_table_mb", 500)
	growth_limit = _setting("growth_alert_percent", 20)
	found: set[str] = set()

	_snapshot(
		WHOLE_DATABASE, sum(item["rows"] for item in stats),
		sum(item["data_mb"] for item in stats), sum(item["index_mb"] for item in stats),
	)

	for item in stats:
		name = item["doctype"] or item["table"]
		if item["total_mb"] >= large_mb:
			found.add(_upsert_issue(
				"Large Table", item["table"], "High" if item["total_mb"] >= large_mb * 4 else "Medium",
				_("{0} uses {1} MB on disk.").format(name, f"{item['total_mb']:,.0f}"),
				_("Check whether old records can be archived or cleared by a log retention setting."),
				ref_doctype=name,
			))
		if item["free_mb"] >= RECLAIM_MB and item["free_mb"] >= item["total_mb"] * 0.2:
			found.add(_upsert_issue(
				"Reclaimable Space", item["table"], "Low",
				_("{0} holds {1} MB of unused space.").format(name, f"{item['free_mb']:,.0f}"),
				_("An administrator can run OPTIMIZE TABLE in a quiet period, after a backup."),
				ref_doctype=name,
			))

	tracked = frappe.get_all(
		TRACKED,
		filters={"enabled": 1},
		fields=["name", "max_size_mb", "max_rows", "track_records", "track_size", "track_growth", "growth_percent"],
		limit=0,
	)
	for row in tracked:
		item = by_doctype.get(row.name)
		if not item:
			continue
		records = _measure(row, item)
		over = []
		if row.track_size and flt(row.max_size_mb) and item["total_mb"] >= flt(row.max_size_mb):
			over.append(_("{0} MB (limit {1} MB)").format(f"{item['total_mb']:,.1f}", f"{flt(row.max_size_mb):,.0f}"))
		if row.track_records and cint(row.max_rows) and records >= cint(row.max_rows):
			over.append(_("{0} records (limit {1})").format(f"{records:,}", f"{cint(row.max_rows):,}"))
		if over:
			found.add(_upsert_issue(
				"Large Table", f"limit|{row.name}", "High",
				_("{0} is over its limit: {1}.").format(row.name, ", ".join(over)),
				_("Archive or clear old records, or raise the limit."), ref_doctype=row.name,
			))
		change = growth(row.name) if row.track_growth else None
		limit = cint(row.growth_percent) or growth_limit
		size_grew = change and row.track_size and change["mb_percent"] >= limit and change["mb"] >= 1
		records_grew = change and row.track_records and change["rows_percent"] >= limit and change["rows"] >= 100
		if size_grew or records_grew:
			parts = []
			if row.track_records:
				parts.append(_("{0} records").format(f"{change['rows']:,}"))
			if row.track_size:
				parts.append(_("{0} MB").format(f"{change['mb']:,.1f}"))
			found.add(_upsert_issue(
				"Fast Growth", row.name, "Medium",
				_("{0} grew by {1} in 7 days.").format(row.name, _(" and ").join(parts)),
				_("Find what is creating these records and confirm it is expected."), ref_doctype=row.name,
			))

	# Size problems that are no longer true close themselves.
	for issue in frappe.get_all(
		ISSUE, filters={"status": "Open", "issue_type": ["!=", "Slow Query"]},
		fields=["name", "fingerprint"], limit=0,
	):
		if issue.fingerprint not in found:
			frappe.db.set_value(ISSUE, issue.name, "status", "Resolved")
	return {"tables": len(stats), "tracked": len(tracked)}


def purge() -> None:
	frappe.db.delete(SNAPSHOT, {"snapshot_date": ["<", add_days(nowdate(), -SNAPSHOT_KEEP_DAYS)]})
	days = _setting("retention_days", 180)
	frappe.db.delete(ISSUE, {"status": "Resolved", "last_seen": ["<", add_days(now_datetime(), -days)]})


def daily() -> None:
	scan()
	purge()
