// Shared helpers for the Business Radar desk pages and the alert form.
frappe.provide("business_radar");

Object.assign(business_radar, {
	escape(value) {
		return frappe.utils.escape_html(value === null || value === undefined ? "" : String(value));
	},

	// frappe already shows the server's message; callbacks only update the page.
	request(method, args, { on_success, on_error, btn } = {}) {
		const clean = Object.fromEntries(Object.entries(args || {}).filter(([, v]) => v !== null && v !== undefined));
		return frappe.call({
			method,
			args: clean,
			btn,
			callback(r) {
				try {
					on_success && on_success(r.message);
				} catch (error) {
					// A drawing error must show the retry message, never an endless "Loading".
					console.error(error);
					on_error && on_error(r);
				}
			},
			error: (r) => on_error && on_error(r),
		});
	},

	badge(label, color = "gray") {
		return `<span class="indicator-pill ${color}">${business_radar.escape(label)}</span>`;
	},

	severity_badge(severity) {
		const colors = { Critical: "red", High: "orange", Medium: "yellow", Low: "blue" };
		return business_radar.badge(__(severity), colors[severity] || "gray");
	},

	datetime(value) {
		return value ? frappe.datetime.str_to_user(value) : "";
	},

	format_value(value, unit, currency) {
		if (value === null || value === undefined) return "—";
		const number = (n, p) => format_number(n, null, p);
		if (unit === "currency") return `${currency || ""} ${number(value, 2)}`.trim();
		if (unit === "ratio") return `${number(value * 100, 1)}%`;
		if (unit === "days") return __("{0} days", [number(value, Number.isInteger(value) ? 0 : 1)]);
		return number(value, Number.isInteger(value) ? 0 : 2);
	},

	loading($el) {
		$el.html(`<div class="br-card br-empty" role="status">${__("Loading…")}</div>`);
	},

	// A message with an optional button, used for empty and error states.
	message($el, text, label, action) {
		$el.html(
			`<div class="br-card br-empty"><p>${business_radar.escape(text)}</p>${
				label ? `<button class="btn btn-default btn-sm">${business_radar.escape(label)}</button>` : ""
			}</div>`
		);
		if (action) $el.find("button").on("click", action);
	},

	is_admin() {
		return frappe.session.user === "Administrator" || frappe.user.has_role("Business Radar Administrator");
	},

	run_all_checks(btn, after) {
		business_radar.request("business_radar.api.monitoring.run_all", {}, {
			btn,
			on_success(result) {
				frappe.show_alert({
					message: __("Queued {0} checks. Results appear in about a minute.", [result.queued]),
					indicator: "green",
				});
				after && setTimeout(after, 5000);
			},
		});
	},
});

Object.assign(business_radar, {
	hero(label, value, note, aside = "") {
		const h = business_radar.escape;
		return `<div class="br-hero"><div><div class="br-hero-label">${h(label)}</div>
			<div class="br-hero-value">${h(value)}</div><div class="br-hero-note">${h(note)}</div></div>${aside}</div>`;
	},

	// Horizontal bars for one measure. items: [{label, count, key}]
	bars(items, attr = "") {
		const h = business_radar.escape;
		const max = Math.max(...items.map((i) => i.count), 1);
		return items
			.map(
				(i) => `<div class="br-bar-row compact ${attr ? "br-click" : ""}" ${attr ? `${attr}="${h(i.key)}" tabindex="0" role="button"` : ""}>
					<div class="br-bar-name">${h(i.label)}</div>
					<div class="br-bar-track">${i.count ? `<div class="br-bar" style="width:${(i.count / max) * 100}%"><span class="s1" style="flex:1"></span></div>` : ""}</div>
					<div class="br-bar-value">${h(i.count)}</div></div>`
			)
			.join("");
	},

	// Tooltips for any element carrying data-tip.
	tips($root) {
		let $tip = $root.children(".br-tip");
		if (!$tip.length) $tip = $('<div class="br-tip" hidden></div>').appendTo($root);
		$root.find("[data-tip]").on("mouseenter mousemove focus", function (e) {
			const box = this.getBoundingClientRect();
			$tip.text($(this).attr("data-tip")).prop("hidden", false);
			$tip.css({
				left: Math.min((e.clientX || box.left) + 14, window.innerWidth - $tip.outerWidth() - 8),
				top: (e.clientY || box.bottom) + 14,
			});
		}).on("mouseleave blur", () => $tip.prop("hidden", true));
	},
});

// Pick several DocTypes to track at once: search, filter by app, tick, add.
business_radar.add_doctypes = function (after) {
	const h = business_radar.escape;
	const picked = new Set();
	let rows = [];
	const SHOWN = 100;
	const dialog = new frappe.ui.Dialog({
		title: __("Add DocTypes to track"),
		size: "large",
		fields: [
			{ fieldname: "search", fieldtype: "Data", label: __("Search"), placeholder: __("Type part of a name or module") },
			{ fieldtype: "Column Break" },
			{ fieldname: "app", fieldtype: "Select", label: __("App"), options: [{ value: "", label: __("All apps") }], change: paint },
			{ fieldtype: "Section Break" },
			{ fieldname: "list", fieldtype: "HTML" },
			{ fieldtype: "Section Break", label: __("What to track") },
			{ fieldname: "track_records", fieldtype: "Check", label: __("Number of records"), default: 1 },
			{ fieldtype: "Column Break" },
			{ fieldname: "track_size", fieldtype: "Check", label: __("Size on disk"), default: 1 },
			{ fieldtype: "Column Break" },
			{ fieldname: "track_growth", fieldtype: "Check", label: __("Growth"), default: 1 },
		],
		primary_action_label: __("Add"),
		primary_action(values) {
			if (!picked.size) return frappe.msgprint(__("Tick at least one DocType."));
			if (!values.track_records && !values.track_size) {
				return frappe.msgprint(__("Choose number of records or size on disk."));
			}
			business_radar.request(
				"business_radar.api.database.track",
				{
					doctypes: JSON.stringify([...picked]),
					track_records: values.track_records,
					track_size: values.track_size,
					track_growth: values.track_growth,
				},
				{
					btn: dialog.get_primary_btn(),
					on_success(result) {
						dialog.hide();
						frappe.show_alert({ message: __("Now tracking {0} more.", [result.added]), indicator: "green" });
						after && after();
					},
				}
			);
		},
	});
	const $list = dialog.fields_dict.list.$wrapper;
	dialog.fields_dict.search.$input.on("input", frappe.utils.debounce(paint, 150));

	function matches() {
		const text = (dialog.get_value("search") || "").toLowerCase();
		const app = dialog.get_value("app");
		return rows.filter((r) => (!app || r.app === app) && (!text || `${r.name} ${r.module}`.toLowerCase().includes(text)));
	}

	function count_label() {
		dialog.get_primary_btn().text(picked.size ? __("Add {0}", [picked.size]) : __("Add"));
	}

	function paint() {
		const found = matches();
		const shown = found.slice(0, SHOWN);
		$list.html(`<div class="br-pick-head"><label><input type="checkbox" data-all> ${h(__("Tick all shown"))}</label>
			<span class="text-muted">${h(__("{0} of {1} shown, largest first", [shown.length, found.length]))}</span></div>
			<div class="br-pick">${
				shown
					.map(
						(r) => `<label><input type="checkbox" value="${h(r.name)}" ${picked.has(r.name) ? "checked" : ""}>
							<span><b>${h(r.name)}</b> <span class="text-muted">${h(r.module)}${r.child ? " · " + h(__("child table")) : ""}</span></span>
							<span class="text-muted">${h(__("{0} MB", [format_number(r.mb, null, 2)]))}</span></label>`
					)
					.join("") || `<p class="text-muted">${h(__("Nothing matches."))}</p>`
			}</div>`);
		$list.find(".br-pick input").on("change", function () {
			this.checked ? picked.add(this.value) : picked.delete(this.value);
			count_label();
		});
		$list.find("[data-all]").on("change", function () {
			const on = this.checked;
			$list.find(".br-pick input").prop("checked", on).trigger("change");
		});
	}

	dialog.show();
	$list.html(`<p class="text-muted">${h(__("Loading…"))}</p>`);
	business_radar.request("business_radar.api.database.candidates", {}, {
		on_success(data) {
			rows = data;
			const apps = [...new Set(rows.map((r) => r.app))].sort();
			dialog.set_df_property("app", "options", [{ value: "", label: __("All apps") }, ...apps.map((a) => ({ value: a, label: a }))]);
			paint();
		},
		on_error: () => $list.html(`<p class="text-muted">${h(__("Could not load the list. Close and try again."))}</p>`),
	});
};
