import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from business_radar.monitoring import custom
from business_radar.monitoring.registry import get_rule, validate_parameters


class BusinessRadarMonitoringRule(Document):
	def before_naming(self):
		if self.rule_type == "Custom" and not self.rule_code:
			words = re.sub(r"[^A-Z0-9]+", "_", (self.rule_name or "").upper()).strip("_")
			# Names written in Arabic or other scripts leave nothing to build a code from.
			self.rule_code = f"CUS_{words[:50]}" if words else f"CUS_{frappe.generate_hash(length=8).upper()}"

	def validate(self):
		if self.rule_type == "Custom":
			if cint(self.cooldown_hours) < 0:
				frappe.throw(_("Cooldown cannot be negative."))
			if self.parameters:
				frappe.throw(_("Custom rules have no parameters."))
			custom.validate(self)
			return
		if get_rule(self.rule_code) is None:
			frappe.throw(_("Rule {0} is not registered.").format(self.rule_code))
		try:
			validate_parameters(self.rule_code, {row.param_key: row.param_value for row in self.parameters})
		except ValueError as exc:
			frappe.throw(str(exc))
		if cint(self.cooldown_hours) < 0 or cint(self.lookback_days) < 1:
			frappe.throw(_("Cooldown cannot be negative and lookback must be at least 1 day."))
