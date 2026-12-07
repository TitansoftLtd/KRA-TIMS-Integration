// Copyright (c) 2026, Titansoft Limited and contributors
// KRA VAT Report: output VAT per invoice and credit note with its KRA Control Unit (CU) numbers.
// Tenant / Property pickers offer only the selected company's records (plus its
// subsidiaries while Include Subsidiaries is ticked); changing either clears them.
{ // block scope: report scripts share the page's global scope
const SCOPED_FIELDS = ["customer", "property"];
const scoped_query = (method) => () => ({
	query: "property_management.property_management.utils.report_filters." + method,
	filters: {
		company: frappe.query_report.get_filter_value("company"),
		include_subsidiaries: frappe.query_report.get_filter_value("include_subsidiaries"),
	},
});
const clear_scoped = () => {
	const qr = frappe.query_report;
	const values = {};
	SCOPED_FIELDS.forEach((f) => { if (qr.get_filter_value(f)) values[f] = ""; });
	if (Object.keys(values).length) qr.set_filter_value(values);
	else qr.refresh();
};

frappe.query_reports["KRA VAT Report"] = {
	filters: [
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", reqd: 1,
		  default: frappe.defaults.get_user_default("Company"),
		  description: __("A group company includes its subsidiaries while Include Subsidiaries is ticked"),
		  on_change: clear_scoped },
		{ fieldname: "include_subsidiaries", label: __("Include Subsidiaries"), fieldtype: "Check", default: 1,
		  on_change: clear_scoped },
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", reqd: 1,
		  default: frappe.datetime.month_start(frappe.datetime.add_months(frappe.datetime.get_today(), -1)) },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", reqd: 1,
		  default: frappe.datetime.month_end(frappe.datetime.add_months(frappe.datetime.get_today(), -1)) },
		{ fieldname: "customer", label: __("Customer"), fieldtype: "Link", options: "Customer",
		  get_query: scoped_query("customer_query") },
		{ fieldname: "property", label: __("Property"), fieldtype: "Link", options: "Property", get_query: scoped_query("property_query"),
		  description: __("A building includes its units") },
		{ fieldname: "cu_status", label: __("CU Status"), fieldtype: "Select", options: ["", "Signed", "Not Signed"].join("\n") },
	],
	onload(report) {
		report.page.add_inner_button(__("Download Billing Report"), () => {
			const filters = report.get_filter_values(true);
			if (!filters) return;
			const url = "/api/method/tims_integration.kra_tims_integration.report.kra_vat_report.kra_vat_report.download_billing_report"
				+ "?filters=" + encodeURIComponent(JSON.stringify(filters));
			window.open(frappe.urllib.get_full_url(url));
		});
	},
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "cu_status" && data) {
			const colour = { Signed: "green", Failed: "red", "Awaiting Signing": "orange" }[data.cu_status];
			if (colour) value = `<span class="indicator-pill ${colour}">${value}</span>`;
		}
		if (column.fieldname === "journal_entry" && data && data.journal_entry) {
			value = data.journal_entry.split(", ").map((je) =>
				`<a href="${frappe.utils.get_form_link("Journal Entry", je)}" target="_blank">${frappe.utils.escape_html(je)}</a>`
			).join(", ");
		}
		return value;
	},
};
}
