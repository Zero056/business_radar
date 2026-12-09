import json

import frappe
from frappe.tests.utils import FrappeTestCase

from business_radar.api import database as api
from business_radar.database import recorder, scanner
from business_radar.database.queries import doctypes_in, normalize


class TestDatabaseMonitoring(FrappeTestCase):
	def test_stored_query_has_no_values(self):
		text = normalize("select * from `tabCustomer` where name='Secret #1' and x in (1,2,3) and y=\"a'b\" -- hi")
		self.assertNotIn("Secret", text)
		self.assertNotIn("a'b", text)
		self.assertIn("in (?)", text)
		self.assertNotIn("hi", text)

	def test_same_query_with_other_values_groups_together(self):
		self.assertEqual(normalize("select 1 from `tabItem` where a=5"), normalize("select 2 from `tabItem` where a=9"))
		self.assertEqual(doctypes_in("select * from `tabSales Invoice` join `tabItem`"), ["Sales Invoice", "Item"])

	def test_slow_query_is_recorded_and_wrapper_removed(self):
		frappe.cache().delete_value(recorder.QUEUE_KEY)
		settings = frappe.get_cached_doc("Business Radar Settings")
		previous = settings.slow_query_ms, settings.record_slow_queries
		settings.slow_query_ms, settings.record_slow_queries = 50, 1
		try:
			recorder.start(method="test.job")
			frappe.db.sql("select sleep(0.08), 'private value'")
			recorder.finish()
		finally:
			settings.slow_query_ms, settings.record_slow_queries = previous
		self.assertNotIn("sql", vars(frappe.local.db))
		entries = list(recorder.queued_entries())
		self.assertEqual(len(entries), 1)
		self.assertNotIn("private", json.dumps(entries))

	def test_scan_snapshots_tracked_doctype_and_flags_limit(self):
		api.track(json.dumps(["Role"])) if not frappe.db.exists(scanner.TRACKED, "Role") else None
		frappe.db.set_value(scanner.TRACKED, "Role", {"enabled": 1, "max_rows": 1})
		scanner.scan()
		self.assertTrue(frappe.db.exists(scanner.SNAPSHOT, {"ref_doctype": "Role"}))
		issue = frappe.db.get_value(scanner.ISSUE, {"ref_doctype": "Role", "status": "Open"})
		self.assertTrue(issue)
		api.set_issue_status(issue, "Ignored")
		scanner.scan()
		self.assertEqual(frappe.db.get_value(scanner.ISSUE, issue, "status"), "Ignored")

	def test_single_doctype_cannot_be_tracked(self):
		doc = frappe.get_doc({"doctype": scanner.TRACKED, "ref_doctype": "System Settings"})
		self.assertRaises(frappe.ValidationError, doc.insert)

	def test_only_chosen_things_are_tracked(self):
		if not frappe.db.exists(scanner.TRACKED, "Has Role"):
			frappe.get_doc({"doctype": scanner.TRACKED, "ref_doctype": "Has Role"}).insert()
		doc = frappe.get_doc(scanner.TRACKED, "Has Role")
		doc.update({"enabled": 1, "track_records": 0, "track_size": 1, "max_rows": 1})
		doc.save()
		scanner.scan()
		self.assertEqual(frappe.db.get_value(scanner.TRACKED, "Has Role", "record_count"), 0)
		self.assertFalse(frappe.db.exists(scanner.ISSUE, {"ref_doctype": "Has Role", "status": "Open", "issue_type": "Large Table"}))
		doc.reload()
		doc.track_size = 0
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_new_tracking_shows_numbers_at_once(self):
		frappe.db.delete(scanner.TRACKED, {"name": ["in", ["DocPerm", "Gender"]]})
		self.assertEqual(api.track(json.dumps(["DocPerm", "Gender"]), track_growth=0)["added"], 2)
		row = frappe.get_doc(scanner.TRACKED, "DocPerm")
		self.assertTrue(row.record_count)
		self.assertTrue(row.last_scanned_on)
		self.assertEqual(row.track_growth, 0)
		names = {item["name"] for item in api.candidates()}
		self.assertNotIn("DocPerm", names)
		self.assertNotIn("System Settings", names)

	def test_dashboard_is_for_administrators(self):
		frappe.set_user("Guest")
		try:
			self.assertRaises(frappe.PermissionError, api.get_dashboard)
		finally:
			frappe.set_user("Administrator")
