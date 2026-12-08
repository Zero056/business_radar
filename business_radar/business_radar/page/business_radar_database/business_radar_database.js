frappe.pages["business-radar-database"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Database"), single_column: true });
	const $body = $('<div class="br-page br-db"></div>').appendTo(page.main);
	const br = business_radar;
	const h = br.escape;
	const API = "business_radar.api.database.";
	let sequence = 0;
	let data = null;
	let table_view = false;

	page.set_primary_action(__("Scan now"), () => post("scan_now", {}, __("Scan finished."), page.btn_primary), "refresh");
	page.set_secondary_action(__("Add DocTypes"), () => br.add_doctypes(load));

	function post(method, args, message, btn) {
		br.request(API + method, args, {
			btn,
			on_success() {
				frappe.show_alert({ message, indicator: "green" });
				load();
			},
		});
	}

	const track = (doctypes) => post("track", { doctypes: JSON.stringify(doctypes) }, __("Now tracking."));

	function load() {
		const ticket = ++sequence;
		if (!data) br.loading($body);
		br.request(API + "get_dashboard", {}, {
			on_success(result) {
				if (ticket !== sequence) return;
				data = result;
				render();
			},
			on_error() {
				if (ticket === sequence) br.message($body, __("Could not read the database figures."), __("Try again"), load);
			},
		});
	}

	const size = (mb) =>
		mb >= 1024 ? `${format_number(mb / 1024, null, 2)} GB` : `${format_number(mb, null, mb < 10 ? 2 : 1)} MB`;
	const count = (n) => format_number(n, null, 0);
	const label_of = (item) => item.doctype || item.table;

	function stat(label, value, note, tone = "") {
		return `<div class="br-tile ${tone}"><div class="br-tile-label">${h(label)}</div>
			<div class="br-tile-value">${h(value)}</div><div class="br-muted">${h(note)}</div></div>`;
	}

	function largest_tables() {
		const rows = data.top_tables;
		const max = Math.max(...rows.map((r) => r.total_mb), 0.01);
		const action = (r) =>
			r.tracked
				? `<span class="br-muted">${h(__("Tracked"))}</span>`
				: r.doctype
				? `<button class="btn btn-default btn-xs" data-track="${h(r.doctype)}">${h(__("Track"))}</button>`
				: "";
		if (table_view) {
			return `<table class="br-table"><thead><tr><th>${h(__("DocType"))}</th><th>${h(__("Records (approx.)"))}</th>
				<th>${h(__("Data"))}</th><th>${h(__("Indexes"))}</th><th>${h(__("Total"))}</th><th></th></tr></thead><tbody>${rows
					.map(
						(r) => `<tr><td>${h(label_of(r))}</td><td>${count(r.rows)}</td><td>${size(r.data_mb)}</td>
							<td>${size(r.index_mb)}</td><td>${size(r.total_mb)}</td><td>${action(r)}</td></tr>`
					)
					.join("")}</tbody></table>`;
		}
		return rows
			.map((r) => {
				const tip = `${label_of(r)}\n${__("Data")}: ${size(r.data_mb)}\n${__("Indexes")}: ${size(r.index_mb)}\n${__(
					"Records (approx.)"
				)}: ${count(r.rows)}`;
				return `<div class="br-bar-row" data-tip="${h(tip)}" tabindex="0">
					<div class="br-bar-name">${h(label_of(r))}</div>
					<div class="br-bar-track"><div class="br-bar" style="width:${(r.total_mb / max) * 100}%">
						<span class="s1" style="flex:${r.data_mb}"></span><span class="s2" style="flex:${r.index_mb}"></span>
					</div></div>
					<div class="br-bar-value">${size(r.total_mb)}</div>
					<div class="br-bar-action">${action(r)}</div></div>`;
			})
			.join("");
	}

	// Single series over time: line with a light wash, and a hover target per point.
	function trend(points, width, height, compact) {
		const values = points.map((p) => p.mb);
		let low = Math.min(...values);
		let high = Math.max(...values);
		const pad = (high - low) * 0.15 || high * 0.1 || 1;
		low = Math.max(0, low - pad);
		high += pad;
		const left = compact ? 2 : 70;
		const right = compact ? 2 : 12;
		const top = 8;
		const bottom = compact ? 4 : 24;
		const first = Date.parse(points[0].date);
		const span = Date.parse(points[points.length - 1].date) - first || 1;
		const x = (p) => left + ((Date.parse(p.date) - first) / span) * (width - left - right);
		const y = (v) => top + (1 - (v - low) / (high - low)) * (height - top - bottom);
		const line = points.map((p, i) => `${i ? "L" : "M"}${x(p).toFixed(1)},${y(p.mb).toFixed(1)}`).join("");
		const area = `${line}L${x(points[points.length - 1]).toFixed(1)},${height - bottom}L${x(points[0]).toFixed(1)},${
			height - bottom
		}Z`;
		const grid = compact
			? ""
			: [low, (low + high) / 2, high]
					.map(
						(v) => `<line class="grid" x1="${left}" x2="${width - right}" y1="${y(v)}" y2="${y(v)}"/>
						<text x="${left - 8}" y="${y(v) + 4}" text-anchor="end">${h(size(v))}</text>`
					)
					.join("") +
			  `<text x="${left}" y="${height - 6}">${h(frappe.datetime.str_to_user(points[0].date))}</text>
			   <text x="${width - right}" y="${height - 6}" text-anchor="end">${h(
					frappe.datetime.str_to_user(points[points.length - 1].date)
			   )}</text>`;
		const dots = points
			.map((p) => {
				const tip = `${frappe.datetime.str_to_user(p.date)}\n${size(p.mb)}\n${__("{0} records", [count(p.row_count)])}`;
				return `<g data-tip="${h(tip)}"><circle class="hit" cx="${x(p)}" cy="${y(p.mb)}" r="12"/>
					<circle class="dot" cx="${x(p)}" cy="${y(p.mb)}" r="${compact ? 2.5 : 4}"/></g>`;
			})
			.join("");
		return `<svg class="br-trend" viewBox="0 0 ${width} ${height}" role="img" aria-label="${h(__("Size over time"))}">
			${grid}<path class="area" d="${area}"/><path class="line" d="${line}"/>${dots}</svg>`;
	}

	function tracked_cards() {
		if (!data.tracked.length) {
			const biggest = data.top_tables.filter((t) => t.doctype).slice(0, 5);
			return `<div class="br-empty"><p>${h(__("Choose DocTypes to follow their records and size every day."))}</p>
				<button class="btn btn-primary btn-sm" data-track-top="${h(JSON.stringify(biggest.map((t) => t.doctype)))}">
				${h(__("Track the 5 largest"))}</button></div>`;
		}
		return `<div class="br-grid">${data.tracked
			.map((row) => {
				const change = row.track_growth ? row.growth : null;
				const parts = [];
				if (change && row.track_records) parts.push(`${change.rows >= 0 ? "+" : ""}${count(change.rows)} ${__("records")}`);
				if (change && row.track_size) parts.push(`${change.mb >= 0 ? "+" : ""}${size(change.mb)}`);
				const delta = !row.track_growth
					? ""
					: parts.length
					? `<span class="br-delta">${h(parts.join(" · "))} ${h(__("in 7 days"))}</span>`
					: `<span class="br-muted">${h(__("Growth shows after two days"))}</span>`;
				const records = h(__("{0} records", [count(row.record_count || 0)]));
				return `<div class="br-card br-lift">
					<a href="/app/business-radar-tracked-doctype/${encodeURIComponent(row.name)}"><b>${h(row.name)}</b></a>
					${row.enabled ? "" : `<span class="br-muted"> · ${h(__("Paused"))}</span>`}
					<div class="br-number">${row.track_size ? size(row.size_mb || 0) : records}</div>
					${row.track_size && row.track_records ? `<div>${records}</div>` : ""}
					${row.track_size && row.history.length > 1 ? trend(row.history, 220, 48, true) : ""}
					${delta}</div>`;
			})
			.join("")}</div>`;
	}

	function issue_chart() {
		const entries = Object.entries(data.by_type);
		if (!entries.length) {
			return `<div class="br-empty"><div class="br-ok">✓</div>${h(__("No open database issues."))}</div>`;
		}
		const max = Math.max(...entries.map(([, n]) => n));
		return entries
			.map(
				([type, n]) => `<div class="br-bar-row compact"><div class="br-bar-name">${h(__(type))}</div>
					<div class="br-bar-track"><div class="br-bar" style="width:${(n / max) * 100}%"><span class="s1" style="flex:1"></span></div></div>
					<div class="br-bar-value">${count(n)}</div></div>`
			)
			.join("");
	}

	function issue_list() {
		if (!data.issues.length) return "";
		const rows = data.issues
			.map(
				(issue) => `<tr><td>${br.severity_badge(issue.severity)}</td>
					<td><a href="/app/business-radar-database-issue/${encodeURIComponent(issue.name)}"><b>${h(__(issue.issue_type))}</b></a>
						<div>${h(issue.details)}</div><div class="br-muted">${h(issue.suggestion)}</div>
						${
							issue.query_text
								? `<details><summary>${h(__("Show query"))}</summary><pre>${h(issue.query_text)}</pre>
									<div class="br-muted">${h(__("Seen in {0}", [issue.source]))}</div></details>`
								: ""
						}</td>
					<td>${h(__("{0}×", [count(issue.occurrences || 1)]))}<div class="br-muted">${h(br.datetime(issue.last_seen))}</div></td>
					<td class="br-actions"><button class="btn btn-default btn-xs" data-issue="${h(issue.name)}" data-status="Resolved">${h(__("Resolve"))}</button>
						<button class="btn btn-default btn-xs" data-issue="${h(issue.name)}" data-status="Ignored">${h(__("Ignore"))}</button></td></tr>`
			)
			.join("");
		return `<div class="br-card"><h5>${h(__("Open issues"))}</h5><table class="br-table"><tbody>${rows}</tbody></table></div>`;
	}

	function render() {
		const t = data.totals;
		const recording = data.recording
			? __("Recording queries slower than {0} ms", [count(data.slow_query_ms)])
			: __("Slow query recording is off");
		const history =
			data.history.length > 1
				? trend(data.history, 640, 220, false)
				: `<div class="br-empty">${h(
						data.history.length
							? __("The first snapshot is saved. The trend appears after tomorrow's scan.")
							: __("No snapshots yet. Click Scan now to take the first one.")
				  )}</div>`;
		$body.html(`
			<div class="br-hero">
				<div><div class="br-hero-label">${h(__("Database size"))}</div>
					<div class="br-hero-value">${size(t.total_mb)}</div>
					<div class="br-hero-note">${h(__("{0} tables", [count(t.tables)]))} · ${h(recording)}</div></div>
				<a class="br-hero-link" href="/app/business-radar-settings">${h(__("Change thresholds"))}</a>
			</div>
			<div class="br-grid">
				${stat(__("Data"), size(t.data_mb), __("Records on disk"))}
				${stat(__("Indexes"), size(t.index_mb), __("Space used to search faster"))}
				${stat(__("Open issues"), count(t.open_issues), t.open_issues ? __("Need a look") : __("All clear"), t.open_issues ? "warn" : "good")}
				${stat(__("Slow queries"), count(t.slow_queries), t.slow_queries ? __("Open query patterns") : __("None recorded"), t.slow_queries ? "warn" : "good")}
			</div>
			<div class="br-card">
				<div class="br-card-head"><h5>${h(__("Largest tables"))}</h5>
					<div class="br-legend"><span><i class="s1"></i>${h(__("Data"))}</span><span><i class="s2"></i>${h(__("Indexes"))}</span>
					<button class="btn btn-default btn-xs" data-view>${h(table_view ? __("Show chart") : __("Show table"))}</button></div></div>
				${largest_tables()}
			</div>
			<div class="br-split">
				<div class="br-card"><h5>${h(__("Database size, last 90 days"))}</h5>${history}</div>
				<div class="br-card"><h5>${h(__("Open issues by type"))}</h5>${issue_chart()}</div>
			</div>
			<div class="br-card"><h5>${h(__("Tracked DocTypes"))}</h5>${tracked_cards()}</div>
			${issue_list()}
			<div class="br-tip" hidden></div>`);
		bind();
	}

	function bind() {
		const $tip = $body.find(".br-tip");
		$body.find("[data-tip]").on("mouseenter mousemove focus", function (e) {
			const box = this.getBoundingClientRect();
			const x = e.clientX || box.left + box.width / 2;
			const y = e.clientY || box.bottom;
			$tip.text($(this).attr("data-tip")).prop("hidden", false);
			$tip.css({ left: Math.min(x + 14, window.innerWidth - $tip.outerWidth() - 8), top: y + 14 });
		});
		$body.find("[data-tip]").on("mouseleave blur", () => $tip.prop("hidden", true));
		$body.find("[data-view]").on("click", () => {
			table_view = !table_view;
			render();
		});
		$body.find("[data-track]").on("click", function () {
			track([$(this).attr("data-track")]);
		});
		$body.find("[data-track-top]").on("click", function () {
			track(JSON.parse($(this).attr("data-track-top")));
		});
		$body.find("[data-issue]").on("click", function () {
			const status = $(this).attr("data-status");
			post("set_issue_status", { name: $(this).attr("data-issue"), status }, __("Marked as {0}.", [__(status)]), $(this));
		});
	}

	wrapper.br_reload = load;
};

frappe.pages["business-radar-database"].on_page_show = (wrapper) => wrapper.br_reload();
