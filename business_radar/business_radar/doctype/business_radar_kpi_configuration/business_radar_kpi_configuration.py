import frappe
from frappe import _
from frappe.model.document import Document

from business_radar.analytics.kpi.definitions import KPI_DEFINITIONS


class BusinessRadarKPIConfiguration(Document):
	def validate(self):
		definition = next((item for item in KPI_DEFINITIONS if item.code == self.kpi_code), None)
		if definition is None:
			frappe.throw(_("{0} is not a known KPI.").format(self.kpi_code))
		self.kpi_label = definition.label
		self.kpi_group = definition.group
