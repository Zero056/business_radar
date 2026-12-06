// Readers see the article as a clean page. Administrators can switch to the Markdown source.
frappe.ui.form.on("Business Radar Guide", {
	refresh(frm) {
		// Each article opens for reading; a new one opens for writing.
		show(frm, frm.is_new());
		add_toggle(frm);
	},
});

function add_toggle(frm) {
	if (frm.is_new() || !(frm.perm[0] && frm.perm[0].write)) return;
	const label = frm.br_editing ? __("Show article") : __("Edit article");
	frm.add_custom_button(label, () => {
		// Switch in place: a form refresh would put the reading view straight back.
		frm.remove_custom_button(label);
		show(frm, !frm.br_editing);
		add_toggle(frm);
	});
}

function show(frm, editing) {
	frm.br_editing = editing;
	for (const field of ["title", "summary", "sort_order", "content"]) {
		frm.toggle_display(field, editing);
	}
	frm.toggle_display("article", !editing);
	if (!editing) {
		const h = frappe.utils.escape_html;
		frm.get_field("article").$wrapper.html(
			`<div class="br-article"><p class="text-muted">${h(frm.doc.summary || "")}</p>${frappe.markdown(frm.doc.content || "")}</div>`
		);
	}
}
