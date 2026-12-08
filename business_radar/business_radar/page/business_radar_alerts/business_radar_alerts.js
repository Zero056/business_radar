frappe.pages["business-radar-alerts"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Alert Center"), single_column: true });
	const $body = $('<div class="br-page br-db"></div>').appendTo(page.main);
	const $chips = $('<div class="br-chips"></div>').appendTo($body);
	const $list = $("<div></div>").appendTo($body);
	const br = business_radar;
	const h = br.escape;
	const PAGE_LENGTH = 20;
	const CLOSED = ["Resolved", "Dismissed", "False Positive"];
	const state = { start: 0, sequence: 0, silent: false, shown: false, severity: "" };

	const filter_defs = [
		{ fieldname: "search", label: __("Search title"), fieldtype: "Data" },
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company" },
		{
			fieldname: "status",
			label: __("Status"),
			fieldtype: "Select",
			options: ["", "Open", "New", "Acknowledged", "Investigating", "Action Required", "Waiting for Approval", "In Progress", ...CLOSED].join("\n"),
		},
		{ fieldname: "category", label: __("Area"), fieldtype: "Select", options: "\nFinancial\nSales\nInventory\nOperations" },
		{
			fieldname: "assigned",
			label: __("Assigned"),
			fieldtype: "Select",
			options: [
				{ value: "", label: __("Anyone") },
				{ value: "me", label: __("Me") },
				{ value: "nobody", label: __("Nobody") },
			],
		},
	];
	page.filters = {};
	filter_defs.forEach((def) => {
		page.filters[def.fieldname] = page.add_field({
			...def,
			change() {
				if (state.silent) return;
				state.start = 0;
				load();
			},
		});
	});
	page.set_secondary_action(__("Refresh"), () => load(), "refresh");

	const values = () => {
		const result = {};
		Object.entries(page.filters).forEach(([key, field]) => {
			result[key] = field.get_value() || null;
		});
		return result;
	};

	// Set filters without reloading once per field, then load once.
	async function show() {
		const options = frappe.route_options;
		frappe.route_options = null;
		state.silent = true;
		if (options && Object.keys(options).length) {
			state.start = 0;
			state.severity = options.severity || "";
			for (const [key, field] of Object.entries(page.filters)) {
				await field.set_value(options[key === "assigned" ? "assigned" : key] || "");
			}
		} else if (!state.shown) {
			await page.filters.status.set_value("Open");
		}
		state.silent = false;
		state.shown = true;
		load();
	}

	function load() {
		const ticket = ++state.sequence;
		if (!$list.children().length) br.loading($list);
		br.request(
			"business_radar.api.alerts.list_alerts",
			{ ...values(), severity: state.severity || null, start: state.start, page_length: PAGE_LENGTH },
			{
				on_success(data) {
					if (ticket !== state.sequence) return;
					if (!data.rows.length && state.start > 0) {
						state.start = 0;
						return load();
					}
					render_chips(data.by_severity);
					render(data);
				},
				on_error() {
					if (ticket !== state.sequence) return;
					br.message($list, __("Could not load alerts."), __("Try again"), load);
				},
			}
		);
	}

	function render_chips(counts) {
		const total = Object.values(counts).reduce((a, b) => a + b, 0);
		$chips.html(
			["", "Critical", "High", "Medium", "Low", "Informational"]
				.map(
					(name) => `<button class="br-chip br-sev-${name || "All"} ${state.severity === name ? "is-active" : ""}"
						data-chip="${name}" aria-pressed="${state.severity === name}">${h(name ? __(name) : __("All"))}
						<b>${name ? counts[name] || 0 : total}</b></button>`
				)
				.join("")
		);
		$chips.find("[data-chip]").on("click", function () {
			state.severity = $(this).attr("data-chip");
			state.start = 0;
			load();
		});
	}

	function render(data) {
		if (!data.rows.length) {
			br.message($list, __("No alerts match these filters."), __("Clear filters"), () => {
				frappe.route_options = { status: "Open" };
				show();
			});
			return;
		}
		const cards = data.rows
			.map((row) => {
				const closed = CLOSED.includes(row.status);
				const buttons = closed
					? ""
					: `${row.status === "New" ? `<button class="btn btn-default btn-xs" data-ack="${h(row.name)}">${h(__("Acknowledge"))}</button>` : ""}
						${row.assigned_to === frappe.session.user ? "" : `<button class="btn btn-default btn-xs" data-take="${h(row.name)}">${h(__("Assign to me"))}</button>`}`;
				return `<div class="br-item br-sev-${h(row.severity)}">
					<div class="br-item-main"><a href="/app/business-radar-alert/${encodeURIComponent(row.name)}"><b>${h(row.alert_title)}</b></a>
						<div class="br-muted">${h(__(row.category))} · ${h(row.company)} · ${h(__("seen {0}×", [row.occurrences]))}
							· ${h(br.datetime(row.detected_on))}</div></div>
					<div class="br-item-tags">${br.severity_badge(row.severity)} ${br.badge(__(row.status), closed ? "green" : "blue")}
						<span class="br-muted">${h(row.assigned_to || __("Unassigned"))}</span></div>
					<div class="br-actions">${buttons}</div></div>`;
			})
			.join("");
		const from = state.start + 1;
		const to = state.start + data.rows.length;
		$list.html(`${cards}<div class="br-pager">
			<span class="br-muted">${h(__("Showing {0}–{1} of {2}", [from, to, data.total]))}</span>
			<span><button class="btn btn-default btn-sm" data-page="-1" ${state.start === 0 ? "disabled" : ""}>${h(__("Previous"))}</button>
			<button class="btn btn-default btn-sm" data-page="1" ${to >= data.total ? "disabled" : ""}>${h(__("Next"))}</button></span></div>`);
		$list.find("[data-page]").on("click", function () {
			state.start = Math.max(0, state.start + Number($(this).attr("data-page")) * PAGE_LENGTH);
			load();
		});
		act("[data-ack]", "set_status", (name) => ({ name, status: "Acknowledged" }), "data-ack");
		act("[data-take]", "assign", (name) => ({ name, user: frappe.session.user }), "data-take");
	}

	// The server checks permission; a refusal is shown by frappe and the list stays.
	function act(selector, method, args, attr) {
		$list.find(selector).on("click", function () {
			br.request(`business_radar.api.alerts.${method}`, args($(this).attr(attr)), {
				btn: $(this),
				on_success() {
					frappe.show_alert({ message: __("Saved"), indicator: "green" });
					load();
				},
			});
		});
	}

	wrapper.br_show = show;
};

frappe.pages["business-radar-alerts"].on_page_show = (wrapper) => wrapper.br_show();
