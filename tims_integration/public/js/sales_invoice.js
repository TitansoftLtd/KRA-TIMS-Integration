frappe.ui.form.on("Sales Invoice", {
	refresh: function (frm) {
		if (frm.doc.docstatus !== 1 || frm.doc.is_opening === "Yes") return;
		// The company's TIMS Settings decide how its invoices are signed:
		// Device = ERPNext sends the invoice; Manual = signed on a Type A device and keyed in.
		frappe.call({
			method: "tims_integration.customization.sales_invoice.get_kra_mode",
			args: { company: frm.doc.company },
			callback: function (r) {
				const mode = r.message || {};
				if (!mode.enabled) return;
				// Not for KRA (residential tenancy, before the signing start date): no buttons,
				// unless details were already recorded and may need correcting.
				if (!frm.doc.custom_needs_kra_signing && !frm.doc.custom_invoice_signed) return;
				if (mode.method === "Manual") {
					tims_integration_manual_buttons(frm, mode);
				} else {
					tims_integration_device_button(frm);
				}
			},
		});
	},

	custom_exempted_customer: function (frm) {
		if (frm.doc.custom_exempted_customer) {
			frm.clear_table("taxes");
			frm.refresh_field("taxes");
		}
	},

	before_save: function (frm) {
		if (frm.doc.custom_exempted_customer && frm.doc.taxes && frm.doc.taxes.length > 0) {
			frappe.throw(
				__("Please Clear the Sales Taxes Tables Before Saving for Exempted Customers")
			);
		}
	},
});

function tims_integration_device_button(frm) {
	if (frm.doc.custom_invoice_signed) return;
	frm.add_custom_button(
		frm.doc.custom_kra_device_logs_table && frm.doc.custom_kra_device_logs_table.length
			? __("Retry Invoice Signing")
			: __("Sign with KRA"),
		function () {
			frappe.call({
				method: "tims_integration.customization.sales_invoice.retry_invoice_signing",
				args: {
					invoice_name: frm.doc.name,
				},
				callback: function (r) {
					if (r.message && r.message.success) {
						frappe.msgprint(__("Invoice Signed Successfully"));
						frm.reload_doc();
					} else {
						if (r.message && r.message.error) {
							frappe.throw(r.message.error);
						} else {
							frappe.throw(__("Invoice Signing Failed"));
						}
					}
				},
				error: function () {
					frappe.throw(__("Error occurred while signing invoice"));
				},
			});
		},
		__("More Actions")
	);
}

function tims_integration_manual_buttons(frm, mode) {
	const signed = !!frm.doc.custom_invoice_signed;
	if (!signed) {
		frm.dashboard.set_headline_alert(
			mode.can_enter
				? __("Awaiting KRA details: enter the CU Invoice No. and CU Serial No. from the Type A device receipt (More Actions > Enter KRA Details).")
				: __("Awaiting KRA details from the Type A device. An Accounts Manager enters them."),
			"orange"
		);
	}
	if (!mode.can_enter) return;
	if (!signed) {
		frm.add_custom_button(__("Enter KRA Details"), () => tims_integration_kra_dialog(frm, false), __("More Actions"));
	} else {
		frm.add_custom_button(__("Correct KRA Details"), () => tims_integration_kra_dialog(frm, true), __("More Actions"));
	}
}

function tims_integration_kra_dialog(frm, correction) {
	const esc = frappe.utils.escape_html;
	const fields = [
		{
			fieldtype: "HTML",
			options: `<p class="text-muted small">${__("Copy these from the receipt the Type A device printed for {0}.", [esc(frm.doc.name)])}</p>`,
		},
		{
			fieldname: "cu_invoice_number",
			fieldtype: "Data",
			label: __("CU Invoice No."),
			reqd: 1,
			default: correction ? frm.doc.custom_cu_invoice_number : "",
		},
		{
			fieldname: "cu_serial_number",
			fieldtype: "Data",
			label: __("CU Serial No."),
			reqd: 1,
			default: correction ? frm.doc.custom_cu_serial_number : "",
		},
		{
			fieldname: "signed_on",
			fieldtype: "Datetime",
			label: __("Date & Time signed"),
			reqd: 1,
			default: correction ? frm.doc.custom_cu_signed_on : frappe.datetime.now_datetime(),
		},
	];
	if (correction) {
		fields.push({ fieldname: "reason", fieldtype: "Small Text", label: __("Reason for the correction"), reqd: 1 });
	}
	const d = new frappe.ui.Dialog({
		title: correction ? __("Correct KRA Details") : __("Enter KRA Details"),
		fields: fields,
		primary_action_label: __("Save"),
		primary_action(values) {
			frappe.call({
				method: "tims_integration.customization.sales_invoice.record_kra_details",
				args: Object.assign({ invoice_name: frm.doc.name, correction: correction ? 1 : 0 }, values),
				freeze: true,
				callback: function (r) {
					if (r.message && r.message.success) {
						d.hide();
						frappe.show_alert({ message: __("KRA details saved"), indicator: "green" });
						frm.reload_doc();
					}
				},
			});
		},
	});
	d.show();
}
