import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

from business_radar.constants import ROLE_ADMINISTRATOR, ROLE_MANAGER

DECIDED = ("Approved", "Rejected")


class BusinessRadarRecommendation(Document):
	def validate(self):
		before = self.get_doc_before_save()
		previous = before.status if before else "Proposed"
		if self.status == previous:
			if before and (self.approved_by != before.approved_by or self.approved_on != before.approved_on):
				frappe.throw(_("The approver is set automatically."))
			return
		if self.status in DECIDED:
			roles = set(frappe.get_roles())
			if frappe.session.user != "Administrator" and not roles & {ROLE_ADMINISTRATOR, ROLE_MANAGER}:
				frappe.throw(_("Only a manager can approve or reject."), frappe.PermissionError)
			self.approved_by = frappe.session.user
			self.approved_on = now_datetime()
		else:
			self.approved_by = self.approved_on = None
