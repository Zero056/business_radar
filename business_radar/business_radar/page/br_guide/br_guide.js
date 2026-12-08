frappe.pages["br-guide"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("User Guide"), single_column: true });
	const DOCTYPE = "Business Radar Guide";
	const h = (v) => frappe.utils.escape_html(String(v || ""));
	const $root = $(`<div class="br-guide-root guide">
		<div class="guide-hero"><div class="guide-kicker"></div><h2></h2><p></p></div>
		<div class="guide-layout">
			<nav class="guide-side"><input type="search" class="form-control" aria-label="${h(__("Search the guide"))}" placeholder="${h(__("Search the guide"))}"><div class="guide-list"></div></nav>
			<article class="guide-main" tabindex="-1"></article>
		</div></div>`).appendTo(page.main);
	$root.find(".guide-hero .guide-kicker").text(__("Help"));
	$root.find(".guide-hero h2").text(__("Business Radar guide"));
	$root.find(".guide-hero p").text(__("Short answers for everyday work. Pick a topic or search."));
	const $list = $root.find(".guide-list");
	const $main = $root.find(".guide-main");
	const $search = $root.find("input[type=search]");
	let articles = null;
	let current = null;

	if (frappe.model.can_create(DOCTYPE)) {
		page.set_secondary_action(__("New article"), () => frappe.new_doc(DOCTYPE));
	}

	function load() {
		if (!articles) $main.html(`<p class="text-muted">${h(__("Loading…"))}</p>`);
		frappe.call({
			method: "frappe.client.get_list",
			args: { doctype: DOCTYPE, fields: ["name", "title", "summary", "content"], order_by: "sort_order asc, title asc", limit_page_length: 0 },
			callback(r) {
				articles = r.message || [];
				const wanted = frappe.get_route()[1] || current;
				current = (articles.find((a) => a.name === wanted) || articles[0] || {}).name;
				render();
			},
			error() {
				$main.html(`<p>${h(__("Could not load the guide."))}</p><button class="btn btn-default btn-sm">${h(__("Try again"))}</button>`);
				$main.find("button").on("click", load);
			},
		});
	}

	const matches = () => {
		const text = ($search.val() || "").trim().toLowerCase();
		return articles.filter((a) => !text || `${a.title} ${a.summary} ${a.content}`.toLowerCase().includes(text));
	};

	function render_list() {
		const found = matches();
		$list.html(
			found
				.map((a) => `<button type="button" class="guide-item ${a.name === current ? "is-active" : ""}" data-name="${h(a.name)}" ${a.name === current ? 'aria-current="page"' : ""}>
					<b>${h(a.title)}</b><span>${h(a.summary)}</span></button>`)
				.join("") || `<p class="text-muted">${h(__("Nothing matches your search."))}</p>`
		);
		$list.find("[data-name]").on("click", function () {
			open($(this).attr("data-name"));
		});
	}

	function open(name) {
		current = name;
		render();
		frappe.set_route("br-guide", name);
		$main[0].scrollIntoView({ behavior: "smooth", block: "nearest" });
	}

	function render() {
		render_list();
		const index = articles.findIndex((a) => a.name === current);
		const article = articles[index];
		if (!article) {
			$main.html(`<p class="text-muted">${h(__("The guide has no articles yet."))}</p>`);
			return;
		}
		const previous = articles[index - 1];
		const next = articles[index + 1];
		const edit = frappe.model.can_write(DOCTYPE)
			? `<button type="button" class="btn btn-default btn-xs" data-edit>${h(__("Edit this article"))}</button>`
			: "";
		$main.html(`<div class="guide-head"><div><h3>${h(article.title)}</h3><p class="text-muted">${h(article.summary)}</p></div>${edit}</div>
			<div class="guide-body" dir="auto">${frappe.markdown(article.content || "")}</div>
			<div class="guide-pager">
				${previous ? `<button type="button" class="btn btn-default" data-go="${h(previous.name)}">${h(__("Back"))}: ${h(previous.title)}</button>` : "<span></span>"}
				${next ? `<button type="button" class="btn btn-primary" data-go="${h(next.name)}">${h(__("Next"))}: ${h(next.title)}</button>` : "<span></span>"}
			</div>`);
		$main.find("[data-go]").on("click", function () {
			open($(this).attr("data-go"));
		});
		$main.find("[data-edit]").on("click", () => frappe.set_route("Form", DOCTYPE, current));
	}

	$search.on("input", () => articles && render_list());
	wrapper.guide_show = load;
};

frappe.pages["br-guide"].on_page_show = (wrapper) => wrapper.guide_show();
