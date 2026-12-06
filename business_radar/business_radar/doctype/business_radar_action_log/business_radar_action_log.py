import frappe
from frappe import _
from frappe.model.document import Document


class BusinessRadarActionLog(Document):
	def validate(self):
		if not self.is_new():
			frappe.throw(_("The action log is append-only."))

	def on_trash(self):
		frappe.throw(_("The action log is append-only."))
