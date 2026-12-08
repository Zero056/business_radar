frappe.pages["business-radar-monitoring"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Monitoring"),
		single_column: true,
	});
	const $body = $('<div class="br-page br-db"></div>').appendTo(page.main);
	const h = business_radar.escape;
	const PAGE_LENGTH = 20;
	const state = { start: 0, total: 0, rule: null, status: null, is_admin: false, sequence: 0, timer: null };
	const $rules = $("<div></div>").appendTo($body);
	const $runs = $("<div></div>").appendTo($body);

	page.rule_field = page.add_field({
		fieldname: "rule",
		label: __("Rule"),
		fieldtype: "Link",
		options: "Business Radar Monitoring Rule",
		change() {
			state.rule = page.rule_field.get_value() || null;
			state.start = 0;
			load_runs();
		},
	});
	page.status_field = page.add_field({
		fieldname: "status",
		label: __("Run Status"),
		fieldtype: "Select",
		options: ["", "Running", "Success", "Failed", "Stale"].join("\n"),
		change() {
			state.status = page.status_field.get_value() || null;
			state.start = 0;
			load_runs();
		},
	});

	// The button is only a convenience. The server re-checks the Administrator role on every run.
	state.is_admin = business_radar.is_admin();
	page.set_secondary_action(__("Refresh"), () => reload(), "refresh");
	if (state.is_admin) {
		page.set_primary_action(__("Run all checks"), () => business_radar.run_all_checks(page.btn_primary, reload));
		page.add_inner_button(__("New rule"), () => frappe.new_doc("Business Radar Monitoring Rule", { rule_type: "Custom" }));
	}

	function reload() {
		load_rules();
		load_runs();
	}

	function load_rules() {
		if (!$rules.children().length) business_radar.loading($rules);
		business_radar.request("business_radar.api.monitoring.list_rules", {}, {
			on_success(rules) {
				render_rules(rules);
			},
			on_error() {
				business_radar.message($rules, __("Could not load rules."), __("Try again"), load_rules);
			},
		});
	}

	// One card per check: is it healthy, what did it find, and how did the last runs go.
	function render_rules(rules) {
		const br = business_radar;
		state.names = Object.fromEntries(rules.map((r) => [r.name, r.rule_name]));
		// History may have drawn first with codes; redraw it with names.
		if (state.rows) render_runs(state.rows);
		const enabled = rules.filter((r) => r.enabled);
		const failing = enabled.filter((r) => r.last_status === "Failed");
		const never = enabled.filter((r) => !r.last_run_on);
		const last = rules.map((r) => r.last_run_on).filter(Boolean).sort().pop();
		const headline = failing.length
			? __("{0} failing", [failing.length])
			: never.length
			? __("{0} not run yet", [never.length])
			: __("All healthy");
		const side = `<div class="br-hero-stats">
			<div><b>${enabled.length}</b><span>${h(__("Checks on"))}</span></div>
			<div><b>${rules.length - enabled.length}</b><span>${h(__("Off"))}</span></div>
			<div><b>${rules.reduce((n, r) => n + r.open_alerts, 0)}</b><span>${h(__("Open alerts"))}</span></div></div>`;
		const cards = rules
			.map((rule) => {
				const tone = !rule.enabled ? "off" : rule.last_status === "Failed" ? "bad" : rule.last_run_on ? "good" : "off";
				const word = !rule.enabled ? __("Off") : rule.last_status === "Failed" ? __("Failing") : rule.last_run_on ? __("Healthy") : __("Not run yet");
				const strip = rule.recent
					.map((run) => `<i class="${run.status === "Success" ? "good" : run.status === "Running" ? "run" : "bad"}"
						data-tip="${h(br.datetime(run.started_at) + "\n" + __(run.status))}"></i>`)
					.join("");
				return `<div class="br-card br-lift br-rule ${tone}">
					<div class="br-card-head"><span class="br-muted">${h(__(rule.category))}</span><span class="br-state ${tone}">${h(word)}</span></div>
					<a href="/app/business-radar-monitoring-rule/${encodeURIComponent(rule.name)}"><b>${h(rule.rule_name)}</b></a>
					<div class="br-number">${rule.open_alerts}<small> ${h(__("open alerts"))}</small></div>
					<div class="br-muted">${h(__(rule.frequency))} · ${h(rule.company || __("All companies"))}</div>
					<div class="br-muted">${h(__("Last run"))}: ${h(br.datetime(rule.last_run_on) || __("Never"))}</div>
					<div class="br-strip" aria-label="${h(__("Recent runs, oldest first"))}">${strip}</div>
					${state.is_admin && rule.enabled ? `<button class="btn btn-default btn-xs" data-run="${h(rule.name)}">${h(__("Run now"))}</button>` : ""}
				</div>`;
			})
			.join("");
		$rules.html(`${br.hero(__("Monitoring health"), headline, last ? __("Last run {0}", [br.datetime(last)]) : __("Nothing has run yet"), side)}
			${rules.length ? `<div class="br-grid br-grid-rules">${cards}</div>` : `<div class="br-card br-empty">${h(__("No monitoring rules yet."))}</div>`}`);
		$rules.find("[data-run]").on("click", function () {
			run_rule($(this).data("run"));
		});
		br.tips($rules);
	}

	function run_rule(rule_code) {
		frappe.prompt(
			[
				{
					fieldname: "company",
					label: __("Company (leave empty for all companies)"),
					fieldtype: "Link",
					options: "Company",
				},
			],
			(values) => {
				business_radar.request(
					"business_radar.api.monitoring.run_rule",
					{ rule_code, company: values.company || null },
					{
						on_success(result) {
							frappe.show_alert({
								message: __("Queued {0} run(s).", [result.queued]),
								indicator: "green",
							});
							setTimeout(reload, 4000);
						},
					}
				);
			},
			__("Run {0} now", [rule_code]),
			__("Run")
		);
	}

	function load_runs() {
		const ticket = ++state.sequence;
		clearTimeout(state.timer);
		if (!$runs.children().length) business_radar.loading($runs);
		business_radar.request(
			"business_radar.api.monitoring.list_runs",
			{ rule_code: state.rule, status: state.status, start: state.start, page_length: PAGE_LENGTH },
			{
				on_success(data) {
					if (ticket !== state.sequence) return;
					state.total = data.total;
					render_runs(data.rows);
					if (data.rows.some((run) => run.status === "Running")) {
						state.timer = setTimeout(() => $(wrapper).is(":visible") && load_runs(), 5000);
					}
				},
				on_error() {
					if (ticket !== state.sequence) return;
					business_radar.message($runs, __("Could not load run history."), __("Try again"), load_runs);
				},
			}
		);
	}

	function render_runs(rows) {
		state.rows = rows;
		const body = rows.length
			? rows
					.map(
						(run) => `<tr>
							<td>${h((state.names || {})[run.rule] || run.rule)}<div class="br-muted">${h(run.company)}</div></td>
							<td>${h(__(run.status))}${run.error_message ? `<div class="br-impact-negative">${h(run.error_message)}</div>` : ""}</td>
							<td>${h(__(run.triggered_by || "Scheduler"))}${run.retry_count ? ` · ${h(__("retry {0}", [run.retry_count]))}` : ""}</td>
							<td>${h(business_radar.datetime(run.started_at))}</td>
							<td>${run.duration_ms != null ? h((run.duration_ms / 1000).toFixed(2)) + " s" : "—"}</td>
							<td>${h(run.records_scanned ?? 0)}</td>
							<td>${h(run.alerts_created ?? 0)} / ${h(run.alerts_updated ?? 0)} / ${h(run.alerts_suppressed ?? 0)}</td>
						</tr>`
					)
					.join("")
			: `<tr><td colspan="7" class="br-empty">${h(__("No runs match these filters."))}</td></tr>`;
		const to = state.start + rows.length;
		$runs.html(`<div class="br-card"><h4>${h(__("Execution history"))}</h4>
			<table class="br-table"><thead><tr>
				<th>${h(__("Rule and company"))}</th><th>${h(__("Status"))}</th><th>${h(__("Trigger"))}</th>
				<th>${h(__("Started"))}</th><th>${h(__("Duration"))}</th><th>${h(__("Records scanned"))}</th>
				<th>${h(__("Alerts created / updated / suppressed"))}</th>
			</tr></thead><tbody>${body}</tbody></table>
			<div class="br-pager">
				<span class="br-muted">${h(__("Showing {0}–{1} of {2}", [state.total ? state.start + 1 : 0, to, state.total]))}</span>
				<span>
					<button class="btn btn-default btn-sm" data-page="prev" ${state.start === 0 ? "disabled" : ""}>${h(__("Previous"))}</button>
					<button class="btn btn-default btn-sm" data-page="next" ${to >= state.total ? "disabled" : ""}>${h(__("Next"))}</button>
				</span></div></div>`);
		$runs.find("[data-page=prev]").on("click", () => {
			state.start = Math.max(0, state.start - PAGE_LENGTH);
			load_runs();
		});
		$runs.find("[data-page=next]").on("click", () => {
			state.start += PAGE_LENGTH;
			load_runs();
		});
	}
	wrapper.br_reload = reload;
};

frappe.pages["business-radar-monitoring"].on_page_show = (wrapper) => wrapper.br_reload();
