"""Alert endpoints. Every read and write checks the caller's permission on the server."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, escape_html, now_datetime

from business_radar.audit.action_log import record_action
from business_radar.constants import SEVERITIES
from business_radar.monitoring.alerts import CLOSED_STATUSES, OPEN_STATUSES

ALERT = "Business Radar Alert"
VERDICTS = ("Correct", "Incorrect", "Partially correct")
MAX_PAGE_LENGTH = 100
LIST_FIELDS = [
	"name",
	"alert_title",
	"severity",
	"status",
	"category",
	"rule_code",
	"company",
	"detected_on",
	"assigned_to",
	"occurrences",
	"reopen_count",
]

@frappe.whitelist()
def list_alerts(
	company=None, severity=None, status=None, category=None, assigned=None, start=0, page_length=25, search=None
):
	frappe.has_permission(ALERT, "read", throw=True)
	filters = {}
	for key, value in (("company", company), ("category", category)):
		if value:
			filters[key] = value
	if status == "Open":
		filters["status"] = ["in", list(OPEN_STATUSES)]
	elif status:
		filters["status"] = status
	if assigned == "me":
		filters["assigned_to"] = frappe.session.user
	elif assigned == "nobody":
		filters["assigned_to"] = ["is", "not set"]
	if search:
		filters["alert_title"] = ["like", f"%{search}%"]

	# Counted before the severity filter, so the page can show every severity as a choice.
	by_severity = {
		row.severity: row.total
		for row in frappe.get_list(
			ALERT,
			filters=filters,
			fields=["severity", "count(name) as total"],
			group_by="severity",
			order_by=None,
			limit_page_length=0,
		)
	}
	counts = by_severity
	if severity:
		filters["severity"] = severity
		counts = {severity: by_severity.get(severity, 0)}
	rows = _most_severe_first(
		filters, counts, max(cint(start), 0), min(max(cint(page_length), 1), MAX_PAGE_LENGTH)
	)
	return {"rows": rows, "total": sum(counts.values()), "by_severity": by_severity}


def _most_severe_first(filters: dict, counts: dict, start: int, page_length: int) -> list:
	"""One page ordered by severity rank, then newest. Frappe cannot sort by a custom rank."""
	rows = []
	for severity in SEVERITIES:
		available = counts.get(severity, 0)
		if start >= available:
			start -= available
			continue
		rows += frappe.get_list(
			ALERT,
			filters={**filters, "severity": severity},
			fields=LIST_FIELDS,
			order_by="detected_on desc, name desc",
			start=start,
			page_length=page_length - len(rows),
		)
		start = 0
		if len(rows) >= page_length:
			break
	return rows


def _get(name: str, ptype: str = "read"):
	doc = frappe.get_doc(ALERT, name)
	doc.check_permission(ptype)
	return doc


def _can_read(doctype: str | None, name: str | None) -> bool:
	if not doctype:
		return True
	return bool(frappe.has_permission(doctype, "read", doc=name or None))


@frappe.whitelist()
def get_alert(name: str):
	doc = _get(name)
	evidence = []
	for row in doc.evidence:
		visible = _can_read(row.source_doctype, row.source_name)
		evidence.append(
			{
				"order": row.evidence_order,
				"label": row.fact_label,
				"value": row.fact_value if visible else _("Hidden"),
				"source_doctype": row.source_doctype if visible else None,
				"source_name": row.source_name if visible else None,
				"calculation": row.calculation,
			}
		)
	source_visible = _can_read(doc.related_doctype, doc.related_name)
	return {
		"severity": doc.severity,
		"status": doc.status,
		"evidence_type": doc.evidence_type,
		"explanation": doc.explanation if source_visible else _("Hidden: you do not have access to the source document."),
		"detected_on": doc.detected_on,
		"last_evaluated_on": doc.last_evaluated_on,
		"occurrences": doc.occurrences,
		"reopen_count": doc.reopen_count,
		"detected_value": doc.detected_value if source_visible else None,
		"expected_value": doc.expected_value if source_visible else None,
		"unit": doc.unit,
		"source_visible": source_visible,
		"currency": frappe.get_cached_value("Company", doc.company, "default_currency"),
		"affected_customer": doc.affected_customer,
		"affected_item": doc.affected_item,
		"related_doctype": doc.related_doctype,
		"related_name": doc.related_name,
		"potential_impact": doc.potential_impact,
		"recommended_actions": [line for line in (doc.recommended_actions or "").split("\n") if line],
		"assigned_to": doc.assigned_to,
		"cooldown_until": doc.cooldown_until,
		"resolution": doc.resolution,
		"evidence": evidence,
		"feedback": [
			{"verdict": row.verdict, "by": row.feedback_by, "on": row.feedback_on, "comment": row.comment}
			for row in doc.feedback
		],
		"can_write": bool(doc.has_permission("write")),
	}


def _audit(doc, action: str, parameters: dict) -> None:
	record_action(
		f"alert.{action}",
		"Executed",
		source="User",
		company=doc.company,
		reference_doctype=ALERT,
		reference_name=doc.name,
		parameters=parameters,
	)


def _save(doc) -> None:
	doc.flags.system_update = True
	doc.save()


@frappe.whitelist(methods=["POST"])
def set_status(name: str, status: str, resolution: str | None = None):
	doc = _get(name, "write")
	if status not in OPEN_STATUSES + CLOSED_STATUSES:
		frappe.throw(_("Unknown status."))
	if doc.status in CLOSED_STATUSES:
		frappe.throw(_("This alert is closed. Monitoring reopens it if the problem returns."))
	if status in CLOSED_STATUSES:
		resolution = (resolution or "").strip()
		if not resolution:
			frappe.throw(_("Enter a resolution or reason."))
		now = now_datetime()
		cooldown = cint(frappe.db.get_value("Business Radar Monitoring Rule", doc.rule, "cooldown_hours"))
		doc.resolution = resolution
		doc.resolved_by = frappe.session.user
		doc.resolved_on = now
		doc.closed_on = now
		doc.cooldown_until = add_to_date(now, hours=cooldown)
	doc.status = status
	_save(doc)
	_audit(doc, "set_status", {"status": status})
	return {"status": doc.status}


@frappe.whitelist(methods=["POST"])
def assign(name: str, user: str):
	doc = _get(name, "write")
	if not frappe.db.get_value("User", user, "enabled"):
		frappe.throw(_("Choose an active user."))
	if not frappe.has_permission(ALERT, "read", doc=doc, user=user):
		frappe.throw(_("{0} cannot see this alert. Give them a Business Radar role first.").format(user))
	doc.assigned_to = user
	_save(doc)
	frappe.get_doc(
		{
			"doctype": "Notification Log",
			"subject": _("Alert assigned to you: {0}").format(escape_html(doc.alert_title)),
			"for_user": user,
			"from_user": frappe.session.user,
			"type": "Alert",
			"document_type": ALERT,
			"document_name": doc.name,
		}
	).insert(ignore_permissions=True)
	_audit(doc, "assign", {"user": user})
	return {"assigned_to": user}


@frappe.whitelist(methods=["POST"])
def add_note(name: str, content: str):
	doc = _get(name, "write")
	if not (content or "").strip():
		frappe.throw(_("Enter a note."))
	doc.add_comment("Comment", escape_html(content.strip()))
	_audit(doc, "add_note", {"content": content})
	return {"ok": True}


@frappe.whitelist(methods=["POST"])
def add_feedback(name: str, verdict: str, comment: str | None = None):
	doc = _get(name, "write")
	if verdict not in VERDICTS:
		frappe.throw(_("Unknown verdict."))
	doc.append(
		"feedback",
		{"verdict": verdict, "comment": comment, "feedback_by": frappe.session.user, "feedback_on": now_datetime()},
	)
	_save(doc)
	_audit(doc, "add_feedback", {"verdict": verdict})
	return {"ok": True}
