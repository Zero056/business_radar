import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, nowdate

from business_radar.api import monitoring
from business_radar.monitoring import custom
from business_radar.monitoring.runner import run_rule

RULE = "Business Radar Monitoring Rule"


def _company():
	# Records without a company are checked once, under the default company.
	return frappe.defaults.get_global_default("company") or frappe.get_all(
		"Company", pluck="name", order_by="creation asc", limit=1)[0]


def _rule(**values):
	return frappe.get_doc({"doctype": RULE, "rule_type": "Custom", "category": "Operations", "frequency": "Manual",
		"rule_name": "BR test todo", "document_type": "ToDo", "enabled": 1, **values})


class TestCustomRules(FrappeTestCase):
	def tearDown(self):
		for name in frappe.get_all(RULE, filters={"rule_name": ["like", "BR test%"]}, pluck="name"):
			for doctype, field in (("Business Radar Recommendation", "alert"), ):
				alerts = frappe.get_all("Business Radar Alert", filters={"rule_code": name}, pluck="name")
				if alerts:
					frappe.db.delete(doctype, {field: ["in", alerts]})
			frappe.db.delete("Business Radar Alert", {"rule_code": name})
			frappe.db.delete("Business Radar Detection Run", {"rule": name})
			frappe.db.delete(RULE, {"name": name})
		frappe.db.delete("ToDo", {"description": ["like", "br custom %"]})
		frappe.db.commit()

	def test_status_rule_alerts_only_on_chosen_status(self):
		wanted = frappe.get_doc({"doctype": "ToDo", "description": "br custom open", "status": "Open"}).insert()
		other = frappe.get_doc({"doctype": "ToDo", "description": "br custom closed", "status": "Closed"}).insert()
		rule = _rule(track_field="status", condition="Is one of", condition_value="Open").insert()
		self.assertEqual(rule.name, "CUS_BR_TEST_TODO")
		frappe.db.commit()
		run_rule(rule.name, _company())
		names = frappe.get_all("Business Radar Alert", filters={"rule_code": rule.name}, pluck="related_name", limit=0)
		self.assertIn(wanted.name, names)
		self.assertNotIn(other.name, names)

	def test_date_rule_counts_days(self):
		old = frappe.get_doc({"doctype": "ToDo", "description": "br custom old", "date": add_days(nowdate(), -10)}).insert()
		new = frappe.get_doc({"doctype": "ToDo", "description": "br custom new", "date": nowdate()}).insert()
		rule = _rule(track_field="date", condition="Older than days", days=7)
		names = [row.name for row in custom.matching(rule, None, frappe.utils.getdate())]
		self.assertIn(old.name, names)
		self.assertNotIn(new.name, names)

	def test_condition_must_suit_the_field(self):
		self.assertRaises(frappe.ValidationError, _rule(track_field="status", condition="Older than days").insert)
		self.assertRaises(frappe.ValidationError, _rule(track_field="no_such_field", condition="Is empty").insert)

	def test_preview_creates_nothing_and_is_for_administrators(self):
		before = frappe.db.count("Business Radar Alert")
		data = _rule(track_field="status", condition="Is one of", condition_value="Open").as_dict()
		self.assertIn("count", monitoring.preview_rule(frappe.as_json(data)))
		self.assertEqual(frappe.db.count("Business Radar Alert"), before)
		frappe.set_user("Guest")
		try:
			self.assertRaises(frappe.PermissionError, monitoring.preview_rule, frappe.as_json(data))
		finally:
			frappe.set_user("Administrator")
