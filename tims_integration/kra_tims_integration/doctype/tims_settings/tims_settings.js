// Copyright (c) 2025, Titansoft Limited and contributors
// For license information, please see license.txt

// Company KRA PIN is fetched from the Company's KRA PIN (fetch_from) and read-only.

frappe.ui.form.on("TIMS Settings", {
	test_connection_button(frm) {
		if (frm.is_new()) return;
		{
			frappe.call({
				method: "tims_integration.kra_tims_integration.doctype.tims_settings.tims_settings.test_connection",
				args: { company: frm.doc.company },
				freeze: true,
				freeze_message: __("Contacting the TIMS device..."),
				callback: (r) => {
					const m = r.message || {};
					const esc = frappe.utils.escape_html;
					const rows = (m.checks || []).map((c) =>
						`<tr><td style="width:24px">${c.ok ? "✅" : "❌"}</td><td>${esc(c.label)}</td><td class="text-muted">${esc(c.detail || "")}</td></tr>`
					).join("");
					const la = m.last_attempt;
					const last = la
						? `${__("Last signing attempt")}: <b>${esc(la.status || "")}</b> (HTTP ${esc(la.response_status_code || "-")}) ${__("on")} ${frappe.datetime.str_to_user(la.datetime)} ${__("for")} <a href="/app/sales-invoice/${encodeURIComponent(la.parent)}">${esc(la.parent)}</a>`
						: __("No invoice has been sent to the device yet.");
					const signed = m.last_signed_on
						? `${__("Last invoice signed by KRA")}: ${frappe.datetime.str_to_user(m.last_signed_on)}`
						: __("No invoice signed by KRA yet.");
					frm.reload_doc();
					frappe.msgprint({
						title: m.ok ? __("TIMS device reachable") : __("TIMS connection problem"),
						indicator: m.ok ? "green" : "red",
						message: `<table class="table table-sm">${rows}</table><p>${last}<br>${signed}</p>
							<p class="text-muted small">${__("This test does not sign anything. The access token is only confirmed when an invoice is signed.")}</p>`,
					});
				},
			});
		}
	},
});
