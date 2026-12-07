// Copyright (c) 2026, Titansoft Limited and contributors
// KRA VAT Report: output VAT per invoice and credit note with its KRA Control Unit (CU) numbers.

frappe.query_reports["KRA VAT Report"] = {
	filters: [
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", reqd: 1,
		  default: frappe.defaults.get_user_default("Company"),
		  description: __("A group company includes its subsidiaries while Include Subsidiaries is ticked") },
		{ fieldname: "include_subsidiaries", label: __("Include Subsidiaries"), fieldtype: "Check", default: 1 },
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", reqd: 1,
		  default: frappe.datetime.month_start(frappe.datetime.add_months(frappe.datetime.get_today(), -1)) },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", reqd: 1,
		  default: frappe.datetime.month_end(frappe.datetime.add_months(frappe.datetime.get_today(), -1)) },
		{ fieldname: "customer", label: __("Customer"), fieldtype: "Link", options: "Customer" },
		{ fieldname: "cu_status", label: __("CU Status"), fieldtype: "Select", options: ["", "Signed", "Not Signed"].join("\n") },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "cu_status" && data) {
			const colour = { Signed: "green", Failed: "red", "Awaiting Signing": "orange" }[data.cu_status];
			if (colour) value = `<span class="indicator-pill ${colour}">${value}</span>`;
		}
		return value;
	},
};
