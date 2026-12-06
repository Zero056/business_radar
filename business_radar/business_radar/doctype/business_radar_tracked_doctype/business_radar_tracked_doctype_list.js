frappe.listview_settings["Business Radar Tracked DocType"] = {
	onload(list) {
		list.page.add_inner_button(__("Add many DocTypes"), () => business_radar.add_doctypes(() => list.refresh()));
	},
};
