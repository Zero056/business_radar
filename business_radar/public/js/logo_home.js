/* Clicking the logo goes back to the Frappe desk.
 * The logos are drawn with CSS (::before / ::after), so they cannot take a click themselves.
 * This finds where the logo is painted and treats a click there as a click on a link. */
(function () {
	"use strict";

	var HOME = "/app";
	var TARGETS = [[".br-db .br-hero", "::before"], [".br-db:not(:has(.br-hero))", "::after"], [".br-guide-root .guide-hero", "::before"]];

	function px(value) { return parseFloat(value) || 0; }

	function logoBox(host, pseudo) {
		var logo = getComputedStyle(host, pseudo);
		if (logo.content === "none" || logo.display === "none") return null;
		var width = px(logo.width), height = px(logo.height);
		if (!width || !height) return null;
		var style = getComputedStyle(host);
		var rect = host.getBoundingClientRect();
		var rtl = style.direction === "rtl";
		var left = rect.left + px(style.borderLeftWidth) + px(style.paddingLeft);
		var right = rect.right - px(style.borderRightWidth) - px(style.paddingRight);
		var top, x;
		if (pseudo === "::after") {
			var bottom = rect.bottom - px(style.borderBottomWidth) - px(style.paddingBottom) - px(logo.marginBottom);
			top = bottom - height;
			var centred = px(logo.marginLeft) > 0 && Math.abs(px(logo.marginLeft) - px(logo.marginRight)) < 2;
			x = centred ? (left + right) / 2 - width / 2 : rtl ? right - width : left;
		} else {
			top = rect.top + px(style.borderTopWidth) + px(style.paddingTop) + px(logo.marginTop);
			x = rtl ? right - width : left;
		}
		return { left: x, right: x + width, top: top, bottom: top + height };
	}

	function hit(event) {
		for (var i = 0; i < TARGETS.length; i++) {
			var hosts = document.querySelectorAll(TARGETS[i][0]);
			for (var j = 0; j < hosts.length; j++) {
				var box = logoBox(hosts[j], TARGETS[i][1]);
				if (box && event.clientX >= box.left && event.clientX <= box.right &&
					event.clientY >= box.top && event.clientY <= box.bottom) return hosts[j];
			}
		}
		return null;
	}

	function goHome() {
		if (window.frappe && frappe.set_route && window.cur_page) {
			frappe.set_route("");
		} else {
			window.location.assign(HOME);
		}
	}

	var lastHost = null;
	document.addEventListener("mousemove", function (event) {
		var host = hit(event);
		if (lastHost && lastHost !== host) { lastHost.style.cursor = ""; lastHost.removeAttribute("title"); }
		if (host) { host.style.cursor = "pointer"; host.title = "Back to the desk"; }
		lastHost = host;
	}, { passive: true });

	document.addEventListener("click", function (event) {
		if (event.button !== 0 || event.defaultPrevented || event.target.closest("a, button, input, select, textarea")) return;
		if (hit(event)) { event.preventDefault(); goHome(); }
	});
})();
