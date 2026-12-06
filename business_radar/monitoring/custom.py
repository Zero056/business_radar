"""Rules defined on the Monitoring Rule form: a DocType, one field and a condition.

A rule is data, never code: only the conditions listed here exist, and field names
are checked against the DocType before they reach a query.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import add_days, cint, date_diff, flt, getdate

from business_radar.monitoring.registry import RuleDefinition, RuleOutcome
from business_radar.monitoring.rules.common import evidence_row
from business_radar.monitoring.severity import severity_for

RULE_DOCTYPE = "Business Radar Monitoring Rule"
ROW_LIMIT = 2000

DATE = ("Date", "Datetime")
NUMBER = ("Int", "Float", "Currency", "Percent")
CHOICE = ("Select", "Link")
TEXT = ("Data", "Small Text", "Text", "Long Text", "Read Only", "Dynamic Link", "Attach", "Phone", "Autocomplete")
STANDARD_DATES = {"creation": "Created on", "modified": "Last updated"}
CONDITIONS = {
	"date": ("Older than days", "Due within days", "Is empty", "Is filled"),
	"number": ("Greater than", "Less than", "Equals"),
	"choice": ("Is one of", "Is not one of", "Is empty", "Is filled"),
	"check": ("Is ticked", "Is not ticked"),
	"text": ("Equals", "Is empty", "Is filled"),
}


def kind_of(fieldtype: str) -> str | None:
	if fieldtype in DATE:
		return "date"
	if fieldtype in NUMBER:
		return "number"
	if fieldtype in CHOICE:
		return "choice"
	if fieldtype == "Check":
		return "check"
	if fieldtype in TEXT:
		return "text"
	return None


def watchable_fields(doctype: str) -> list[dict]:
	meta = frappe.get_meta(doctype)
	fields = [
		{"fieldname": df.fieldname, "label": df.label or df.fieldname, "fieldtype": df.fieldtype, "options": df.options}
		for df in meta.fields
		if kind_of(df.fieldtype) and not df.is_virtual
	]
	if meta.is_submittable and not any(item["fieldname"] == "docstatus" for item in fields):
		fields.append({"fieldname": "docstatus", "label": "Document state", "fieldtype": "Select",
			"options": "0\n1"})
	fields += [{"fieldname": k, "label": v, "fieldtype": "Datetime", "options": None} for k, v in STANDARD_DATES.items()]
	for item in fields:
		item["kind"] = kind_of(item["fieldtype"])
	return fields


def find_field(doctype: str, fieldname: str) -> dict | None:
	return next((item for item in watchable_fields(doctype) if item["fieldname"] == fieldname), None)


def lines(value: str | None) -> list[str]:
	return [line.strip() for line in (value or "").split("\n") if line.strip()]


def validate(rule) -> None:
	if not rule.document_type or not rule.track_field or not rule.condition:
		frappe.throw(_("Choose a DocType, a field and a condition."))
	meta = frappe.get_meta(rule.document_type)
	if meta.istable or meta.issingle or meta.is_virtual:
		frappe.throw(_("Choose a DocType that has its own records (not a child table or settings page)."))
	if not frappe.has_permission(rule.document_type, "read"):
		frappe.throw(_("You cannot read {0}, so you cannot monitor it.").format(rule.document_type), frappe.PermissionError)
	field = find_field(rule.document_type, rule.track_field)
	if not field:
		frappe.throw(_("{0} has no field {1} that can be tracked.").format(rule.document_type, rule.track_field))
	if rule.condition not in CONDITIONS[field["kind"]]:
		frappe.throw(_("For {0}, choose one of: {1}.").format(field["label"], ", ".join(CONDITIONS[field["kind"]])))
	if rule.condition in ("Is one of", "Is not one of", "Equals", "Greater than", "Less than") and not lines(rule.condition_value):
		frappe.throw(_("Enter the value to compare with."))
	if rule.condition in ("Older than days", "Due within days") and cint(rule.days) < 0:
		frappe.throw(_("Number of days cannot be negative."))
	if rule.condition in ("Greater than", "Less than") or (rule.condition == "Equals" and field["kind"] == "number"):
		try:
			float(rule.condition_value)
		except ValueError:
			frappe.throw(_("Enter a number."))


def filters_for(rule, field: dict, as_of) -> list:
	"""The query condition. ``as_of`` is today."""
	name, value, days = rule.track_field, (rule.condition_value or "").strip(), cint(rule.days)
	condition = rule.condition
	if condition == "Older than days":
		return [[name, "is", "set"], [name, "<", add_days(as_of, -days)]]
	if condition == "Due within days":
		return [[name, ">=", as_of], [name, "<", add_days(as_of, days + 1)]]
	if condition == "Is one of":
		return [[name, "in", lines(value)]]
	if condition == "Is not one of":
		return [[name, "not in", lines(value)]]
	if condition in ("Greater than", "Less than"):
		return [[name, ">" if condition == "Greater than" else "<", flt(value)]]
	if condition == "Equals":
		return [[name, "=", flt(value) if field["kind"] == "number" else value]]
	if condition in ("Is ticked", "Is not ticked"):
		return [[name, "=", 1 if condition == "Is ticked" else 0]]
	return [[name, "is", "not set" if condition == "Is empty" else "set"]]


def describe_condition(rule, label: str) -> str:
	if rule.condition == "Older than days":
		return _("{0} is more than {1} days old").format(label, cint(rule.days))
	if rule.condition == "Due within days":
		return _("{0} falls due within {1} days").format(label, cint(rule.days))
	value = ", ".join(lines(rule.condition_value))
	return f"{label} {_(rule.condition).lower()} {value}".strip()


def matching(rule, company: str | None, as_of, limit: int = ROW_LIMIT) -> list[dict]:
	meta = frappe.get_meta(rule.document_type)
	field = find_field(rule.document_type, rule.track_field)
	filters = filters_for(rule, field, as_of)
	if company and meta.has_field("company"):
		filters.append(["company", "=", company])
	if meta.is_submittable:
		filters.append(["docstatus", "<", 2])
	columns = ["name", rule.track_field]
	if meta.title_field and meta.has_field(meta.title_field):
		columns.append(meta.title_field)
	if meta.has_field("customer"):
		columns.append("customer")
	return frappe.get_all(
		rule.document_type, filters=filters, fields=list(dict.fromkeys(columns)), order_by="name asc", limit=limit
	)


def _evaluator(rule):
	def evaluate(ctx) -> RuleOutcome:
		meta = frappe.get_meta(rule.document_type)
		# Records without a company would otherwise be reported once for every company.
		if not meta.has_field("company"):
			home = rule.company or frappe.defaults.get_global_default("company") or frappe.get_all("Company", pluck="name", order_by="creation asc", limit=1)[0]
			if ctx.company != home:
				return RuleOutcome()
		field = find_field(rule.document_type, rule.track_field)
		if not field:
			frappe.throw(_("The tracked field no longer exists on {0}.").format(rule.document_type))
		rows = matching(rule, ctx.company, ctx.period_end)
		outcome = RuleOutcome(records_scanned=len(rows), complete=len(rows) < ROW_LIMIT)
		reason = describe_condition(rule, field["label"])
		for row in rows:
			value = row.get(rule.track_field)
			detected, expected, unit = None, None, None
			if field["kind"] == "date" and value:
				detected = float(abs(date_diff(ctx.period_end, getdate(value))))
				expected, unit = float(cint(rule.days)), "days"
			elif field["kind"] == "number":
				detected, expected, unit = flt(value), flt(rule.condition_value), "number"
			severity = rule.severity or "Medium"
			if ctx.severity_bands and detected is not None and rule.condition != "Due within days":
				severity = severity_for(detected, ctx.severity_bands) or severity
			title = row.get(meta.title_field) if meta.title_field else None
			shown = "" if value is None else str(value)
			outcome.findings.append({
				"entity_key": f"{rule.document_type}:{row.name}",
				"title": f"{rule.rule_name}: {title or row.name}",
				"severity": severity,
				"explanation": _("{0} {1}: {2}. Current value: {3}.").format(
					_(rule.document_type), row.name, reason, shown or _("empty")),
				"potential_impact": rule.description or "",
				"recommended_actions": lines(rule.action_text),
				"evidence_type": "Fact",
				"evidence": [
					evidence_row(1, _(rule.document_type), row.name, rule.document_type, row.name, "name"),
					evidence_row(2, field["label"], shown or _("empty"), rule.document_type, row.name,
						rule.track_field, reason, ctx.period_end),
				],
				"detected_value": detected,
				"expected_value": expected,
				"unit": unit,
				"related_doctype": rule.document_type,
				"related_name": row.name,
				"affected_customer": row.get("customer"),
				"snapshot": {"rule": rule.name, "field": rule.track_field, "condition": rule.condition, "value": shown},
			})
		return outcome

	return evaluate


def get_definition(code: str) -> RuleDefinition | None:
	if not frappe.db.exists(RULE_DOCTYPE, {"name": code, "rule_type": "Custom"}):
		return None
	rule = frappe.get_doc(RULE_DOCTYPE, code)
	return RuleDefinition(
		code=code, name=rule.rule_name, category=rule.category, target_doctype=rule.document_type,
		description=rule.description or "", evaluate=_evaluator(rule),
	)


def unreadable_rule_codes(user: str) -> list[str]:
	"""Custom rules over a DocType the user cannot read. Their alerts name its records."""
	rules = frappe.get_all(RULE_DOCTYPE, filters={"rule_type": "Custom"}, fields=["name", "document_type"], limit=0)
	return [r.name for r in rules if not frappe.has_permission(r.document_type, "read", user=user)]
