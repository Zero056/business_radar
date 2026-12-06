import frappe
from frappe import _
from frappe.model.document import Document


class BusinessRadarDetectionRun(Document):
	def validate(self):
		if not self.is_new():
			frappe.throw(_("Detection runs are a record of what happened and cannot be edited."))
