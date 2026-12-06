// Custom rules: the field list and the allowed conditions follow the chosen DocType.
const BR_CONDITIONS = {
	date: ["Older than days", "Due within days", "Is empty", "Is filled"],
	number: ["Greater than", "Less than", "Equals"],
	choice: ["Is one of", "Is not one of", "Is empty", "Is filled"],
	check: ["Is ticked", "Is not ticked"],
	text: ["Equals", "Is empty", "Is filled"],
};

frappe.ui.form.on("Business Radar Monitoring Rule", {
	setup(frm) {
		frm.set_query("document_type", () => ({ filters: { istable: 0, issingle: 0, is_virtual: 0 } }));
	},
	onload(frm) {
		if (frm.is_new() && !frm.doc.rule_code) frm.set_value({ rule_type: "Custom", enabled: 1 });
	},
	refresh(frm) {
		load_fields(frm);
		if (frm.doc.rule_type === "Custom") frm.add_custom_button(__("Test rule"), () => test_rule(frm));
	},
	rule_type: (frm) => frm.refresh(),
	document_type(frm) {
		frm.set_value({ track_field: "", condition: "", condition_value: "" });
		load_fields(frm);
	},
	track_field(frm) {
		frm.set_value({ condition: "", condition_value: "" });
		set_conditions(frm);
	},
	condition: (frm) => set_value_help(frm),
});

function load_fields(frm) {
	if (frm.doc.rule_type !== "Custom" || !frm.doc.document_type) return;
	const doctype = frm.doc.document_type;
	business_radar.request("business_radar.api.monitoring.rule_fields", { doctype }, {
		on_success(fields) {
			if (frm.doc.document_type !== doctype) return;
			frm.br_fields = fields;
			frm.set_df_property("track_field", "options", [{ value: "", label: "" }].concat(
				fields.map((f) => ({ value: f.fieldname, label: `${__(f.label)} (${__(f.fieldtype)})` }))
			));
			frm.refresh_field("track_field");
			set_conditions(frm);
		},
	});
}

const current_field = (frm) => (frm.br_fields || []).find((f) => f.fieldname === frm.doc.track_field);

function set_conditions(frm) {
	const field = current_field(frm);
	frm.set_df_property("condition", "options", [""].concat(field ? BR_CONDITIONS[field.kind] : []));
	frm.refresh_field("condition");
	set_value_help(frm);
}

// For a status field, offer its values as tick boxes instead of typing them.
function set_value_help(frm) {
	const field = current_field(frm);
	frm.remove_custom_button(__("Choose values"));
	if (!field || field.fieldtype !== "Select" || !["Is one of", "Is not one of", "Equals"].includes(frm.doc.condition)) return;
	frm.add_custom_button(__("Choose values"), () => {
		const chosen = (frm.doc.condition_value || "").split("\n");
		const dialog = new frappe.ui.Dialog({
			title: __(field.label),
			fields: [{
				fieldname: "values", fieldtype: "MultiCheck", columns: 2,
				options: (field.options || "").split("\n").filter(Boolean).map((v) => ({ label: __(v), value: v, checked: chosen.includes(v) })),
			}],
			primary_action_label: __("Use these"),
			primary_action() {
				frm.set_value("condition_value", dialog.fields_dict.values.get_checked_options().join("\n"));
				dialog.hide();
			},
		});
		dialog.show();
	}).addClass("btn-primary");
}

function test_rule(frm) {
	business_radar.request("business_radar.api.monitoring.preview_rule", { rule: JSON.stringify(frm.doc) }, {
		on_success(result) {
			const h = business_radar.escape;
			const rows = result.rows.map((r) => `<tr><td>${h(r.name)}</td><td>${h(r.value ?? "")}</td></tr>`).join("");
			frappe.msgprint({
				title: __("{0} records match now{1}", [result.count, result.more ? "+" : ""]),
				message: result.count
					? `<table class="table table-bordered"><tbody>${rows}</tbody></table><p class="text-muted">${h(__("The first 10 are shown. Nothing was created."))}</p>`
					: h(__("No record matches, so this rule would raise no alerts today.")),
			});
		},
	});
}
