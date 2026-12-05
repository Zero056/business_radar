"""Idempotent installation and migration hooks.

Every function here may run many times. Existing administrator changes to KPI
configuration are never overwritten. Only labels and groups, which come from code,
are kept in sync.
"""

from __future__ import annotations

import frappe

from business_radar.constants import BUSINESS_RADAR_ROLES

KPI_CONFIG_DOCTYPE = "Business Radar KPI Configuration"


def before_install() -> None:
	ensure_roles()


def after_install() -> None:
	ensure_roles()
	sync_kpi_configurations()
	sync_monitoring_rules()
	set_database_defaults()
	sync_guide()
	frappe.db.commit()


def after_migrate() -> None:
	ensure_roles()
	sync_kpi_configurations()
	sync_monitoring_rules()
	set_database_defaults()
	sync_guide()
	frappe.db.commit()


def ensure_roles() -> None:
	for role_name in BUSINESS_RADAR_ROLES:
		if not frappe.db.exists("Role", role_name):
			frappe.get_doc({"doctype": "Role", "role_name": role_name, "desk_access": 1}).insert(
				ignore_permissions=True
			)


def sync_kpi_configurations() -> None:
	from business_radar.analytics.kpi.definitions import KPI_DEFINITIONS

	for definition in KPI_DEFINITIONS:
		if frappe.db.exists(KPI_CONFIG_DOCTYPE, definition.code):
			frappe.db.set_value(
				KPI_CONFIG_DOCTYPE,
				definition.code,
				{"kpi_label": definition.label, "kpi_group": definition.group},
				update_modified=False,
			)
			continue
		frappe.get_doc(
			{
				"doctype": KPI_CONFIG_DOCTYPE,
				"kpi_code": definition.code,
				"kpi_label": definition.label,
				"kpi_group": definition.group,
				"enabled": 1,
			}
		).insert(ignore_permissions=True)


def sync_monitoring_rules() -> None:
	"""Create a configuration row for each new rule. Existing rows are never changed."""
	from business_radar.monitoring.registry import get_registered_rules

	for code, rule in get_registered_rules().items():
		if frappe.db.exists("Business Radar Monitoring Rule", code):
			continue
		frappe.get_doc(
			{
				"doctype": "Business Radar Monitoring Rule",
				"rule_code": code,
				"rule_name": str(rule.name),
				"category": rule.category,
				"description": str(rule.description),
				"enabled": int(rule.default_enabled),
				"frequency": rule.default_frequency,
				"cooldown_hours": rule.default_cooldown_hours,
				"lookback_days": rule.default_lookback_days,
				"min_samples": rule.min_samples,
				"parameters": [
					{"param_key": key, "param_value": value} for key, value in rule.default_parameters.items()
				],
				"severity_bands": [
					{"threshold": threshold, "severity": severity}
					for threshold, severity in rule.default_severity_bands
				],
			}
		).insert(ignore_permissions=True)


def set_database_defaults() -> None:
	"""Field defaults do not reach a settings record that already exists."""
	settings = "Business Radar Settings"
	for fieldname, value in (
		("record_slow_queries", 1),
		("slow_query_ms", 1000),
		("large_table_mb", 500),
		("growth_alert_percent", 20),
	):
		if not frappe.db.sql("select 1 from tabSingles where doctype=%s and field=%s", (settings, fieldname)):
			frappe.db.set_single_value(settings, fieldname, value)


def sync_guide() -> None:
	"""Add missing guide articles. Edited articles are left as they are."""
	from business_radar.guide_content import ARTICLES

	for position, (title, summary, markdown) in enumerate(ARTICLES, start=1):
		if frappe.db.exists("Business Radar Guide", title):
			continue
		frappe.get_doc(
			{
				"doctype": "Business Radar Guide",
				"title": title,
				"summary": summary,
				"sort_order": position * 10,
				"content": markdown.strip(),
			}
		).insert(ignore_permissions=True)
