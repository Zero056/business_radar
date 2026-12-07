"""Monitoring endpoints: rules, run history and manual runs."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import cint, getdate, nowdate

from business_radar.audit.action_log import record_action
from business_radar.constants import ROLE_ADMINISTRATOR
from business_radar.data_source.scope import get_access_scope
from business_radar.monitoring import custom
from business_radar.monitoring.alerts import OPEN_STATUSES
from business_radar.monitoring.registry import get_rule
from business_radar.monitoring.runner import RULE_DOCTYPE, RUN_DOCTYPE, enqueue_run

MAX_PAGE_LENGTH = 100


def _visible_companies() -> list[str]:
	return [name for name in frappe.get_all("Company", pluck="name") if get_access_scope(name).company_level]


def _is_admin() -> bool:
	return frappe.session.user == "Administrator" or ROLE_ADMINISTRATOR in frappe.get_roles()


@frappe.whitelist()
def list_rules():
	frappe.has_permission(RULE_DOCTYPE, "read", throw=True)
	rules = frappe.get_list(
		RULE_DOCTYPE,
		fields=[
			"name",
			"rule_name",
			"category",
			"enabled",
			"frequency",
			"company",
			"last_run_on",
			"last_status",
		],
		order_by="category, rule_name",
		limit_page_length=0,
	)
	open_alerts = {}
	if frappe.has_permission("Business Radar Alert", "read"):
		open_alerts = {
			row.rule_code: row.total
			for row in frappe.get_list(
				"Business Radar Alert",
				filters={"status": ["in", list(OPEN_STATUSES)]},
				fields=["rule_code", "count(name) as total"],
				group_by="rule_code",
				order_by=None,
				limit_page_length=0,
			)
		}
	companies = _visible_companies()
	for rule in rules:
		rule.open_alerts = open_alerts.get(rule.name, 0)
		recent = frappe.get_all(
			RUN_DOCTYPE,
			filters={"rule": rule.name, "company": ["in", companies]},
			fields=["status", "started_at"],
			order_by="started_at desc",
			limit=14,
		) if companies else []
		rule.recent = recent[::-1]
	return rules


@frappe.whitelist()
def list_runs(rule_code=None, status=None, start=0, page_length=20):
	frappe.has_permission(RUN_DOCTYPE, "read", throw=True)
	# Run counts describe whole companies, so limit them to unrestricted companies.
	companies = _visible_companies()
	if not companies:
		return {"rows": [], "total": 0}
	filters = {"company": ["in", companies]}
	if rule_code:
		filters["rule"] = rule_code
	if status:
		filters["status"] = status

	rows = frappe.get_list(
		RUN_DOCTYPE,
		filters=filters,
		fields=[
			"name",
			"rule",
			"company",
			"status",
			"error_message",
			"triggered_by",
			"retry_count",
			"started_at",
			"duration_ms",
			"records_scanned",
			"alerts_created",
			"alerts_updated",
			"alerts_suppressed",
		],
		order_by="started_at desc",
		start=max(cint(start), 0),
		page_length=min(max(cint(page_length), 1), MAX_PAGE_LENGTH),
	)
	if not _is_admin():
		for row in rows:
			if row.error_message:
				row.error_message = _("Failed. Ask an administrator to check the Error Log.")
	total = frappe.get_list(RUN_DOCTYPE, filters=filters, fields=["count(name) as total"], order_by=None)[0].total
	return {"rows": rows, "total": total}


def _queue(rule_code: str, company: str | None) -> int:
	companies = [company] if company else frappe.get_all("Company", pluck="name")
	for name in companies:
		enqueue_run(rule_code, name, triggered_by="Manual")
	record_action(
		"monitoring.run_rule",
		"Executed",
		source="User",
		company=company,
		reference_doctype=RULE_DOCTYPE,
		reference_name=rule_code,
		parameters={"company": company},
	)
	return len(companies)


def _require_admin(action: str) -> None:
	if not _is_admin():
		record_action(action, "Denied", source="User")
		frappe.db.commit()
		frappe.throw(_("Only a Business Radar Administrator can run monitoring."), frappe.PermissionError)


@frappe.whitelist(methods=["POST"])
def run_rule(rule_code: str, company: str | None = None):
	_require_admin("monitoring.run_rule")
	rule = frappe.get_doc(RULE_DOCTYPE, rule_code)
	if not rule.enabled or get_rule(rule_code) is None:
		frappe.throw(_("This rule is disabled."))
	return {"queued": _queue(rule_code, company or rule.company)}


@frappe.whitelist(methods=["POST"])
def run_all():
	_require_admin("monitoring.run_all")
	rules = frappe.get_all(RULE_DOCTYPE, filters={"enabled": 1}, fields=["name", "company"])
	return {"queued": sum(_queue(rule.name, rule.company) for rule in rules if get_rule(rule.name))}


@frappe.whitelist()
def rule_fields(doctype: str):
	_only_rule_editors()
	frappe.has_permission(doctype, "read", throw=True)
	return custom.watchable_fields(doctype)


@frappe.whitelist(methods=["POST"])
def preview_rule(rule):
	"""What an unsaved custom rule would find right now. Creates nothing."""
	_only_rule_editors()
	doc = frappe.get_doc({**frappe.parse_json(rule), "doctype": RULE_DOCTYPE})
	custom.validate(doc)
	rows = custom.matching(doc, doc.company, getdate(nowdate()))
	return {
		"count": len(rows),
		"more": len(rows) >= custom.ROW_LIMIT,
		"rows": [{"name": row.name, "value": row.get(doc.track_field)} for row in rows[:10]],
	}


def _only_rule_editors() -> None:
	if not _is_admin():
		frappe.throw(_("Only a Business Radar Administrator can set up rules."), frappe.PermissionError)
