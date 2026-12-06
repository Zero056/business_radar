import frappe
from frappe import _
from frappe.model.document import Document

# Fields a user may change by saving the form. Everything else is written by monitoring
# or by the audited actions in business_radar.api.alerts.
USER_EDITABLE = ("due_date",)
SYSTEM_FLAGS = ("system_update", "system_reopen", "system_close")


class BusinessRadarAlert(Document):
	def validate(self):
		if any(self.flags.get(flag) for flag in SYSTEM_FLAGS):
			return
		if self.is_new():
			if frappe.session.user != "Administrator" and not self.flags.ignore_permissions:
				frappe.throw(_("Alerts are created by monitoring."))
			return
		before = self.get_doc_before_save()
		if not before:
			return
		for field in self.meta.fields:
			if field.fieldtype in ("Section Break", "Column Break", "Table") or field.fieldname in USER_EDITABLE:
				continue
			if str(before.get(field.fieldname) or "") != str(self.get(field.fieldname) or ""):
				frappe.throw(_("Use the buttons on the alert to change {0}.").format(_(field.label)))
