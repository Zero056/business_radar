import frappe
from frappe import _
from frappe.model.document import Document

from business_radar.database import scanner


class BusinessRadarTrackedDocType(Document):
	def validate(self):
		if not (self.track_records or self.track_size):
			frappe.throw(_("Choose at least one thing to track: number of records or size on disk."))
		meta = frappe.get_meta(self.ref_doctype)
		if meta.issingle or meta.is_virtual:
			frappe.throw(_("{0} has no database table of its own, so its size cannot be tracked.").format(self.ref_doctype))

	def on_update(self):
		if self.enabled:
			scanner.measure(self)
