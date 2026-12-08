frappe.pages["business-radar-overview"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Radar Overview"), single_column: true });
	const $body = $('<div class="br-page br-db"></div>').appendTo(page.main);
	const br = business_radar;
	const h = br.escape;
	let sequence = 0;
	let data = null;
	let table_view = false;

	const company = page.add_field({
		fieldname: "company",
		label: __("Company"),
		fieldtype: "Link",
		options: "Company",
		change: () => load(),
	});
	page.set_secondary_action(__("Refresh"), () => load(), "refresh");
	if (br.is_admin()) {
		page.set_primary_action(__("Run checks now"), () => br.run_all_checks(page.btn_primary, load));
	}

	function load() {
		const ticket = ++sequence;
		if (!data) br.loading($body);
		br.request("business_radar.api.overview.get_overview", { company: company.get_value() || null }, {
			on_success(result) {
				if (ticket !== sequence) return;
				data = result;
				render();
			},
			on_error: () =>
				ticket === sequence && br.message($body, __("Could not load the overview."), __("Try again"), load),
		});
	}

	function open_alerts(options) {
		frappe.route_options = Object.assign({ status: "Open", company: data.company }, options);
		frappe.set_route("business-radar-alerts");
	}

	// Two measures per day, side by side, on one scale.
	function trend_chart() {
		const days = data.trend;
		if (table_view) {
			const rows = days
				.filter((d) => d.opened || d.closed)
				.map((d) => `<tr><td>${h(frappe.datetime.str_to_user(d.date))}</td><td>${d.opened}</td><td>${d.closed}</td></tr>`)
				.join("");
			return `<table class="br-table"><thead><tr><th>${h(__("Day"))}</th><th>${h(__("Opened"))}</th><th>${h(
				__("Closed")
			)}</th></tr></thead><tbody>${rows}</tbody></table>`;
		}
		const max = Math.max(...days.map((d) => Math.max(d.opened, d.closed)));
		if (!max) return `<div class="br-empty">${h(__("No alerts were opened or closed in the last 30 days."))}</div>`;
		const width = 640;
		const height = 200;
		const left = 32;
		const base = height - 24;
		const slot = (width - left) / days.length;
		const bar = Math.min((slot - 4) / 2, 9);
		const tall = (v) => (v / max) * (base - 10);
		const column = (x, v, cls) => {
			if (!v) return "";
			const size = Math.max(tall(v), 3);
			const r = Math.min(3, bar / 2, size);
			return `<path class="${cls}" d="M${x},${base}v${-(size - r)}q0,${-r} ${r},${-r}h${bar - 2 * r}q${r},0 ${r},${r}v${size - r}z"/>`;
		};
		const grid = [...new Set([0, Math.ceil(max / 2), max])]
			.map(
				(v) => `<line class="grid" x1="${left}" x2="${width}" y1="${base - tall(v)}" y2="${base - tall(v)}"/>
					<text x="${left - 6}" y="${base - tall(v) + 4}" text-anchor="end">${v}</text>`
			)
			.join("");
		const columns = days
			.map((d, i) => {
				const x = left + i * slot + (slot - 2 * bar - 2) / 2;
				const tip = `${frappe.datetime.str_to_user(d.date)}\n${__("Opened")}: ${d.opened}\n${__("Closed")}: ${d.closed}`;
				return `<g data-tip="${h(tip)}"><rect class="hit" x="${left + i * slot}" y="0" width="${slot}" height="${base}"/>
					${column(x, d.opened, "c1")}${column(x + bar + 2, d.closed, "c2")}</g>`;
			})
			.join("");
		return `<svg class="br-trend" viewBox="0 0 ${width} ${height}" role="img" aria-label="${h(__("Alerts opened and closed per day"))}">
			${grid}${columns}<text x="${left}" y="${height - 6}">${h(frappe.datetime.str_to_user(days[0].date))}</text>
			<text x="${width}" y="${height - 6}" text-anchor="end">${h(__("Today"))}</text></svg>`;
	}

	function render() {
		const severities = ["Critical", "High", "Medium", "Low", "Informational"];
		const open = Object.values(data.by_severity).reduce((a, b) => a + b, 0);
		const urgent = (data.by_severity.Critical || 0) + (data.by_severity.High || 0);
		const opened = data.trend.reduce((n, d) => n + d.opened, 0);
		const closed = data.trend.reduce((n, d) => n + d.closed, 0);
		const checked = data.last_run_on
			? __("Last checked {0}", [br.datetime(data.last_run_on)])
			: __("Not checked yet");
		const side = `<div class="br-hero-stats">
			<div><b>${urgent}</b><span>${h(__("Critical or high"))}</span></div>
			<div><b>${opened}</b><span>${h(__("Opened in 30 days"))}</span></div>
			<div><b>${closed}</b><span>${h(__("Closed in 30 days"))}</span></div></div>`;
		const tiles = severities
			.map(
				(name) => `<a href="#" class="br-tile br-lift br-sev-${name}" data-severity="${name}">${br.severity_badge(name)}
					<div class="br-tile-value">${data.by_severity[name] || 0}</div></a>`
			)
			.join("");
		const alerts = data.top_alerts.length
			? data.top_alerts
					.map(
						(row) => `<a class="br-item br-sev-${h(row.severity)}" href="/app/business-radar-alert/${encodeURIComponent(row.name)}">
							<div><b>${h(row.alert_title)}</b><div class="br-muted">${h(__(row.category))} · ${h(
							row.assigned_to || __("Unassigned")
						)}</div></div>${br.severity_badge(row.severity)}</a>`
					)
					.join("")
			: `<div class="br-empty">${h(
					data.last_run_on ? __("No open alerts. Nothing needs your attention.") : __("No checks have run yet.")
			  )}</div>`;
		const status_text = { restricted: __("Restricted"), error: __("Could not calculate"), "n/a": __("No data") };
		const kpis = data.kpis
			.filter((kpi) => kpi.status !== "not_permitted")
			.map(
				(kpi) => `<div class="br-tile" data-tip="${h(kpi.formula)}" tabindex="0"><div class="br-tile-label">${h(__(kpi.label))}</div>
					<div class="br-tile-value">${
						kpi.status === "ok"
							? h(br.format_value(kpi.value, kpi.unit, data.currency))
							: `<span class="br-muted">${h(status_text[kpi.status])}</span>`
					}</div></div>`
			)
			.join("");
		const categories = ["Financial", "Sales", "Inventory", "Operations"].map((name) => ({
			key: name,
			label: __(name),
			count: data.by_category[name] || 0,
		}));
		const warning = data.monitoring_enabled
			? ""
			: `<div class="br-card br-impact-negative">${h(__("Monitoring is turned off in Business Radar Settings."))}</div>`;

		$body.html(`${warning}
			${br.hero(__("Open alerts"), open, `${data.company || __("No company")} · ${checked}`, side)}
			<div class="br-grid br-grid-5">${tiles}</div>
			<div class="br-split">
				<div class="br-card"><div class="br-card-head"><h5>${h(__("Opened and closed, last 30 days"))}</h5>
					<div class="br-legend"><span><i class="s1"></i>${h(__("Opened"))}</span><span><i class="s2"></i>${h(__("Closed"))}</span>
					<button class="btn btn-default btn-xs" data-view>${h(table_view ? __("Show chart") : __("Show table"))}</button></div></div>
					${trend_chart()}</div>
				<div class="br-card"><h5>${h(__("Who is it waiting on?"))}</h5>
					<div class="br-pair">
						<a href="#" class="br-tile br-lift" data-who="mine"><div class="br-tile-value">${data.mine}</div><div class="br-muted">${h(__("Assigned to me"))}</div></a>
						<a href="#" class="br-tile br-lift ${data.unassigned ? "warn" : ""}" data-who="nobody"><div class="br-tile-value">${data.unassigned}</div><div class="br-muted">${h(__("Nobody yet"))}</div></a>
					</div>
					<h5>${h(__("How long open alerts have waited"))}</h5>
					${br.bars(data.ages.map((a) => ({ label: __(a.label), count: a.count })))}</div>
			</div>
			<div class="br-split">
				<div class="br-card"><div class="br-card-head"><h5>${h(__("Needs attention first"))}</h5>
					<a href="#" data-all>${h(__("View all open alerts"))}</a></div>${alerts}</div>
				<div class="br-card"><h5>${h(__("Open by area"))}</h5>${br.bars(categories, "data-category")}</div>
			</div>
			${kpis ? `<h5>${h(__("Business figures, last 30 days"))}</h5><div class="br-grid">${kpis}</div>` : ""}`);
		bind();
	}

	function bind() {
		const go = (selector, options) =>
			$body.find(selector).on("click keydown", function (e) {
				if (e.type === "keydown" && e.key !== "Enter") return;
				e.preventDefault();
				open_alerts(options($(this)));
			});
		go("[data-severity]", ($el) => ({ severity: $el.attr("data-severity") }));
		go("[data-category]", ($el) => ({ category: $el.attr("data-category") }));
		go("[data-who]", ($el) => ({ assigned: $el.attr("data-who") }));
		go("[data-all]", () => ({}));
		$body.find("[data-view]").on("click", () => {
			table_view = !table_view;
			render();
		});
		br.tips($body);
	}

	wrapper.br_reload = load;
};

frappe.pages["business-radar-overview"].on_page_show = (wrapper) => wrapper.br_reload();
