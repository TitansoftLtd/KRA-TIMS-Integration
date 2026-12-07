# Copyright (c) 2026, Titansoft Limited and contributors
"""KRA VAT Report: output VAT per sales invoice and credit note, with the KRA
Control Unit (CU) numbers TIMS returned when it signed each one.

One row per submitted Sales Invoice in the period: customer KRA PIN, taxable
value, VAT rate, VAT, total, the CU Invoice Number, CU Serial Number and signing
time. Invoices KRA has not signed (or that were never sent) show a status instead,
so the list doubles as a reconciliation of what was fiscalised. Credit notes carry
negative values and reduce the VAT. A group company includes its subsidiaries
unless Include Subsidiaries is unticked. Opening-balance invoices are left out:
they are not VAT supplies of the period and are never signed."""

import frappe
from frappe import _
from frappe.utils import cint, flt
from frappe.utils.nestedset import get_descendants_of


def execute(filters=None):
	filters = frappe._dict(filters or {})
	data, multi_company = get_rows(filters)
	return _columns(multi_company), data, None, _chart(data), _summary(data)


def _companies(filters):
	"""The Company filter plus, while Include Subsidiaries is ticked (the default),
	its subsidiaries. The older Companies = "This Company Only" select is still
	honoured for saved links."""
	if not filters.get("company"):
		return []
	if "include_subsidiaries" in filters:
		include = cint(filters.get("include_subsidiaries"))
	else:
		include = filters.get("company_scope") != "This Company Only"
	return [filters.company] + (get_descendants_of("Company", filters.company) if include else [])


def get_rows(filters):
	"""(rows, more than one company?)"""
	companies = _companies(filters)
	conditions = ["si.docstatus = 1", "ifnull(si.is_opening, 'No') != 'Yes'",
		"si.company in %(companies)s", "si.posting_date between %(from_date)s and %(to_date)s"]
	if filters.get("customer"):
		conditions.append("si.customer = %(customer)s")
	status = filters.get("cu_status")
	if status == "Signed":
		conditions.append("si.custom_invoice_signed = 1")
	elif status == "Not Signed":
		conditions.append("ifnull(si.custom_invoice_signed, 0) = 0")

	rows = frappe.db.sql(f"""
		select si.name, si.posting_date, si.company, si.customer, si.customer_name, si.is_return,
			si.return_against, coalesce(nullif(si.custom_customer_tax_id, ''), si.tax_id) as customer_pin,
			si.base_net_total as taxable, si.base_total_taxes_and_charges as vat, si.base_grand_total as total,
			si.custom_exempted_customer as exempted, si.custom_invoice_signed as signed,
			si.custom_needs_kra_signing as needs_signing, si.custom_cu_invoice_number as cu_invoice, si.custom_cu_serial_number as cu_serial,
			si.custom_cu_signed_on as cu_signed_on,
			(select count(*) from `tabKRA Device Logs` l where l.parent = si.name and l.parenttype = 'Sales Invoice') as attempts
		from `tabSales Invoice` si
		where {" and ".join(conditions)}
		order by si.posting_date, si.name""",
		{"companies": tuple(companies) or ("",), "from_date": filters.from_date, "to_date": filters.to_date,
		 "customer": filters.get("customer")}, as_dict=True)

	# A credit / debit note reports the CU number of the invoice it is raised against.
	originals = dict(frappe.get_all(
		"Sales Invoice", filters={"name": ["in", list({r.return_against for r in rows if r.return_against}) or [""]]},
		fields=["name", "custom_cu_invoice_number"], as_list=True))

	data = []
	for r in rows:
		vat = 0.0 if r.exempted else flt(r.vat)
		rate = round(vat / flt(r.taxable) * 100, 1) if flt(r.taxable) else 0
		copied = bool(r.return_against and r.cu_invoice and r.cu_invoice == originals.get(r.return_against) and not r.cu_serial)
		if copied:
			r.cu_invoice = None  # the original's number, copied when the note was created
		if r.signed and not copied:
			cu_status = _("Signed")
		elif r.attempts:
			cu_status = _("Failed")
		elif r.needs_signing:
			cu_status = _("Awaiting Signing")
		else:
			cu_status = _("Not Required")
		data.append(frappe._dict({
			"invoice": r.name, "posting_date": r.posting_date, "company": r.company,
			"type": _("Credit Note") if r.is_return else _("Invoice"), "return_against": r.return_against,
			"customer": r.customer, "customer_name": r.customer_name, "customer_pin": r.customer_pin,
			"vat_rate": f"{rate:g}%", "taxable": flt(r.taxable), "vat": vat, "total": flt(r.total),
			"category": _("Exempt") if r.exempted else (_("Zero-rated") if not vat else _("Standard")),
			"cu_invoice": r.cu_invoice, "cu_serial": r.cu_serial, "cu_signed_on": r.cu_signed_on,
			"cu_status": cu_status,
			"original_cu_invoice": originals.get(r.return_against) if r.return_against else None,
		}))
	return data, len(companies) > 1


def _columns(multi_company):
	cur = lambda label, fieldname, width=120: {"label": label, "fieldname": fieldname, "fieldtype": "Currency", "width": width}
	cols = [
		{"label": _("Invoice Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 95},
		{"label": _("Invoice Number"), "fieldname": "invoice", "fieldtype": "Link", "options": "Sales Invoice", "width": 170},
		{"label": _("Type"), "fieldname": "type", "fieldtype": "Data", "width": 100},
	]
	if multi_company:
		cols.append({"label": _("Company"), "fieldname": "company", "fieldtype": "Link", "options": "Company", "width": 160})
	cols += [
		{"label": _("Customer"), "fieldname": "customer", "fieldtype": "Link", "options": "Customer", "width": 120},
		{"label": _("Customer Name"), "fieldname": "customer_name", "fieldtype": "Data", "width": 200},
		{"label": _("PIN Number"), "fieldname": "customer_pin", "fieldtype": "Data", "width": 120},
		{"label": _("VAT Category"), "fieldname": "category", "fieldtype": "Data", "width": 100},
		cur(_("Taxable Value"), "taxable", 130),
		{"label": _("VAT Rate"), "fieldname": "vat_rate", "fieldtype": "Data", "width": 90},
		cur(_("VAT"), "vat"),
		cur(_("Total"), "total", 130),
		{"label": _("CU Invoice Number"), "fieldname": "cu_invoice", "fieldtype": "Data", "width": 190},
		{"label": _("CU Serial Number"), "fieldname": "cu_serial", "fieldtype": "Data", "width": 150},
		{"label": _("Signed On"), "fieldname": "cu_signed_on", "fieldtype": "Datetime", "width": 150},
		{"label": _("CU Status"), "fieldname": "cu_status", "fieldtype": "Data", "width": 120},
		{"label": _("Original Invoice"), "fieldname": "return_against", "fieldtype": "Link", "options": "Sales Invoice", "width": 160},
		{"label": _("Original CU Invoice Number"), "fieldname": "original_cu_invoice", "fieldtype": "Data", "width": 190},
	]
	return cols


def _chart(data):
	if not data:
		return None
	statuses = [_("Signed"), _("Awaiting Signing"), _("Failed"), _("Not Required")]
	return {"type": "bar", "height": 240, "fieldtype": "Currency", "data": {
		"labels": statuses,
		"datasets": [{"name": _("VAT"), "values": [round(sum(r["vat"] for r in data if r["cu_status"] == s), 2) for s in statuses]}]},
		"colors": ["#10426f"]}


def _summary(data):
	out_vat = sum(r["vat"] for r in data if r["type"] == _("Invoice"))
	cn_vat = sum(r["vat"] for r in data if r["type"] == _("Credit Note"))
	unsigned = [r for r in data if r["cu_status"] in (_("Awaiting Signing"), _("Failed"))]
	return [
		{"label": _("Output VAT (Invoices)"), "value": out_vat, "datatype": "Currency", "indicator": "Blue"},
		{"label": _("VAT on Credit Notes"), "value": cn_vat, "datatype": "Currency", "indicator": "Orange"},
		{"label": _("Net Output VAT"), "value": out_vat + cn_vat, "datatype": "Currency", "indicator": "Green"},
		{"label": _("Signed with CU Numbers"), "value": len([r for r in data if r["cu_status"] == _("Signed")]), "datatype": "Int", "indicator": "Green"},
		{"label": _("Not Yet Signed"), "value": len(unsigned), "datatype": "Int", "indicator": "Red" if unsigned else "Green"},
		{"label": _("VAT Not Yet Signed"), "value": sum(r["vat"] for r in unsigned), "datatype": "Currency", "indicator": "Red" if unsigned else "Green"},
	]
