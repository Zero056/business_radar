import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

LIMITS = {
	"stale_run_timeout_minutes": (5, 1440),
	"max_run_retries": (0, 10),
	"retention_days": (7, 3650),
}


class BusinessRadarSettings(Document):
	def validate(self):
		if cint(self.get("record_slow_queries")) and cint(self.get("slow_query_ms")) < 50:
			frappe.throw(_("The slow query threshold must be at least 50 ms."))
		for fieldname, (low, high) in LIMITS.items():
			if not low <= cint(self.get(fieldname)) <= high:
				frappe.throw(
					_("{0} must be between {1} and {2}.").format(_(self.meta.get_label(fieldname)), low, high)
				)
