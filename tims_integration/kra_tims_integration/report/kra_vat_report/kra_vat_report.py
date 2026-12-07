# Copyright (c) 2026, Titansoft Limited and contributors
"""KRA VAT Report: output VAT per sales invoice and credit note, with the KRA
Control Unit (CU) numbers TIMS returned when it signed each one.

One row per submitted Sales Invoice in the period: customer KRA PIN, taxable
value, VAT, total, the CU Invoice Number, CU Serial Number and signing time.
Invoices KRA has not signed (or that were never sent) show a status instead,
so the list doubles as a reconciliation of what was fiscalised. Credit notes
carry negative values and reduce the VAT. A group company includes its
subsidiaries. Opening-balance invoices are left out: they are not VAT supplies
of the period and are never signed. Residential tenancy invoices are left out too
(no VAT, not signed with KRA): the report covers commercial invoices only.

Laid out like the managing agent's billing report the client's Finance asked us to
follow: Tenant Name, PIN, Invoice Date, Invoice Number, CU Number, Invoice Details,
Rent + VAT, Service Charge + VAT, other charges + VAT, Security Deposit and Net
Amount. Charge type comes from the invoice line (item, else income account); VAT is
split across lines pro rata. Security deposits are receipted by Journal Entry to the
Tenant Deposit Account (property_management), not invoiced: a deposit received in
the period is added to that lease's invoice row, or gets its own row (no VAT) when
the lease has no invoice in the period. Untick Include Subsidiaries to see a group
company's own invoices only."""

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate
from frappe.utils.nestedset import get_descendants_of


def execute(filters=None):
	filters = frappe._dict(filters or {})
	data, multi_company, show_other = get_rows(filters)
	return _columns(multi_company, show_other), data, None, _chart(data), _summary(data)


def _companies(filters):
	"""The Company filter plus, while Include Subsidiaries is ticked (the default),
	its subsidiaries - limited to the companies the user may see. The older
	Companies = "This Company Only" select is still honoured for saved links."""
	if not filters.get("company"):
		return []
	if "include_subsidiaries" in filters:
		include = cint(filters.get("include_subsidiaries"))
	else:
		include = filters.get("company_scope") != "This Company Only"
	if "property_management" in frappe.get_installed_apps():
		from property_management.property_management.utils.tenant_receivables import companies_for

		return companies_for(filters.company, include_subsidiaries=include)
	return [filters.company] + (get_descendants_of("Company", filters.company) if include else [])


def get_rows(filters):
	"""(rows, more than one company?, any other charges?) - shared by the report and
	the billing-report download."""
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
			si.custom_needs_kra_signing as needs_signing, si.custom_lease, si.custom_cu_invoice_number as cu_invoice,
			si.custom_cu_serial_number as cu_serial, si.custom_cu_signed_on as cu_signed_on,
			(select count(*) from `tabKRA Device Logs` l where l.parent = si.name and l.parenttype = 'Sales Invoice') as attempts
		from `tabSales Invoice` si
		where {" and ".join(conditions)}
		order by si.posting_date, si.name""",
		{"companies": tuple(companies) or ("",), "from_date": filters.from_date, "to_date": filters.to_date,
		 "customer": filters.get("customer")}, as_dict=True)

	agreements = dict(frappe.get_all(
		"Lease", filters={"name": ["in", list({r.custom_lease for r in rows if r.custom_lease}) or [""]]},
		fields=["name", "agreement_type"], as_list=True))
	rows = [r for r in rows if not _residential(r, agreements)]

	# A credit / debit note reports the CU number of the invoice it is raised against.
	originals = dict(frappe.get_all(
		"Sales Invoice", filters={"name": ["in", list({r.return_against for r in rows if r.return_against}) or [""]]},
		fields=["name", "custom_cu_invoice_number"], as_list=True))

	split = _charge_split([r.name for r in rows])
	pm = "property_management" in frappe.get_installed_apps()
	deposits = _deposits(companies, filters) if pm else []
	units = _lease_units({r.custom_lease for r in rows} | {d.lease for d in deposits}) if pm else {}
	line_units = {u for p in split.values() for u in p["units"]}
	buildings = _buildings({u for us in units.values() for u in us} | line_units) if pm else {}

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
		data.append({
			"invoice": r.name, "posting_date": r.posting_date, "company": r.company,
			"type": _("Credit Note") if r.is_return else _("Invoice"), "return_against": r.return_against,
			"customer": r.customer, "customer_name": r.customer_name, "customer_pin": r.customer_pin,
			"vat_rate": rate, "taxable": flt(r.taxable), "vat": vat, "total": flt(r.total),
			"category": _("Exempt") if r.exempted else (_("Zero-rated") if not vat else _("Standard")),
			"cu_invoice": r.cu_invoice, "cu_serial": r.cu_serial, "cu_signed_on": r.cu_signed_on,
			"cu_status": cu_status,
			"original_cu_invoice": originals.get(r.return_against) if r.return_against else None,
			"lease": r.custom_lease,
		})
		row = data[-1]
		row.update(_blank_charges())
		parts = split.get(r.name) or {"kinds": [], "net": {}}
		net_total = sum(parts["net"].values())
		for kind, amount in parts["net"].items():
			row[kind] = amount
			row[kind + "_vat"] = vat * amount / net_total if net_total else 0.0
		if not net_total:
			row[OTHER] = flt(r.taxable)
			row[OTHER + "_vat"] = vat
		row["details"] = " & ".join(parts["kinds"]) + (" (" + _("Credit Note") + ")" if r.is_return else "")
		_set_unit(row, (split.get(r.name) or {}).get("units") or units.get(r.custom_lease), buildings)

	by_lease = {}
	for row in data:
		if row["lease"] and row["type"] == _("Invoice"):
			by_lease.setdefault(row["lease"], row)
	for d in deposits:
		row = by_lease.get(d.lease) if d.lease else None
		if row is None:
			if filters.get("cu_status") or (filters.get("customer") and d.customer != filters.customer):
				continue  # a deposit is not a KRA document
			row = {"invoice": None, "posting_date": d.posting_date, "company": d.company, "type": _("Deposit Receipt"),
				"customer": d.customer, "customer_name": d.customer_name, "customer_pin": d.customer_pin,
				"vat_rate": 0, "taxable": 0.0, "vat": 0.0, "total": 0.0, "category": None, "cu_status": None,
				"lease": d.lease, "details": _("Security Deposit")}
			row.update(_blank_charges())
			_set_unit(row, units.get(d.lease), buildings)
			data.append(row)
		else:
			row["details"] = (row["details"] + " & " if row["details"] else "") + _("Security Deposit")
		row["security_deposit"] += flt(d.amount)
		row["journal_entry"] = ", ".join(filter(None, [row.get("journal_entry"), d.voucher]))

	for row in data:
		for k in CHARGES:
			row[k] = flt(row[k], 2)
			row[k + "_vat"] = flt(row[k + "_vat"], 2)
		row["security_deposit"] = flt(row["security_deposit"], 2)
		row["net_amount"] = flt(sum(row[k] + row[k + "_vat"] for k in CHARGES) + row["security_deposit"], 2)
	if filters.get("property") and pm:
		from property_management.property_management.utils.tenant_receivables import units_under

		allowed = set(units_under(filters.property) or [])
		data = [r for r in data if allowed & set(r["_units"])]
	data.sort(key=lambda x: (str(x["posting_date"]), x["invoice"] or x.get("journal_entry") or ""))
	show_other = any(r[OTHER] or r[OTHER + "_vat"] for r in data)
	return data, len(companies) > 1, show_other


RENT, SERVICE, OTHER = "rent", "service_charge", "other_charges"
CHARGES = (RENT, SERVICE, OTHER)
LABELS = {RENT: "Rent", SERVICE: "Service Charge"}


def _blank_charges():
	out = {"details": "", "security_deposit": 0.0, "net_amount": 0.0, "journal_entry": None,
		"building": None, "unit": None}
	for k in CHARGES:
		out[k] = 0.0
		out[k + "_vat"] = 0.0
	return out


def _charge_split(invoices):
	"""{invoice: {"net": {kind: base net}, "kinds": [details labels]}} - Rent / Service
	Charge by the line's item or income account name, anything else Other Charges."""
	lines = frappe.get_all("Sales Invoice Item",
		filters={"parenttype": "Sales Invoice", "parent": ["in", invoices or [""]]},
		fields=["parent", "item_code", "item_name", "income_account", "base_net_amount"]
			+ (["property"] if frappe.get_meta("Sales Invoice Item").has_field("property") else []),
		order_by="idx")
	accounts = dict(frappe.get_all("Account",
		filters={"name": ["in", list({l.income_account for l in lines if l.income_account}) or [""]]},
		fields=["name", "account_name"], as_list=True))
	out = {}
	for l in lines:
		text = " ".join(filter(None, [l.item_code, l.item_name, accounts.get(l.income_account)])).lower()
		kind = SERVICE if "service charge" in text else (RENT if "rent" in text else OTHER)
		label = _(LABELS[kind]) if kind in LABELS else (l.item_name or l.item_code or _("Other Charges"))
		inv = out.setdefault(l.parent, {"net": defaultdict(float), "kinds": [], "units": []})
		if l.get("property") and l.property not in inv["units"]:
			inv["units"].append(l.property)
		inv["net"][kind] += flt(l.base_net_amount)
		if label not in inv["kinds"]:
			inv["kinds"].append(label)
	return out


def _deposits(companies, filters):
	"""Net deposit money received in the period per Journal Entry and lease, on the
	companies' Tenant Deposit Accounts (Property and Utility Settings, one per company)."""
	from property_management.property_management.tenant_deposits import deposit_accounts

	accounts = list(deposit_accounts(companies).values())
	if not accounts:
		return []
	return frappe.db.sql("""
		select je.name as voucher, je.company, je.posting_date, jea.party as customer, c.customer_name,
			c.tax_id as customer_pin, jea.custom_lease as lease,
			sum(jea.credit_in_account_currency - jea.debit_in_account_currency) as amount
		from `tabJournal Entry Account` jea
		join `tabJournal Entry` je on je.name = jea.parent
		left join `tabCustomer` c on c.name = jea.party
		where je.docstatus = 1 and je.company in %(companies)s and jea.account in %(accounts)s
			and jea.party_type = 'Customer' and ifnull(je.is_opening, 'No') != 'Yes'
			and je.posting_date between %(from_date)s and %(to_date)s
		group by je.name, jea.party, jea.custom_lease
		having abs(amount) > 0.005
		order by je.posting_date, je.name""",
		{"companies": tuple(companies), "accounts": tuple(accounts),
		 "from_date": filters.from_date, "to_date": filters.to_date}, as_dict=True)


def _lease_units(leases):
	leases = [l for l in leases if l]
	out = defaultdict(list)
	for r in frappe.get_all("Contract Property Item", filters={"parenttype": "Lease", "parent": ["in", leases or [""]]},
			fields=["parent", "property"], order_by="idx"):
		if r.property and r.property not in out[r.parent]:
			out[r.parent].append(r.property)
	return out


def _buildings(units):
	from property_management.property_management.utils.tenant_receivables import building_of

	return building_of(list(units))


def _set_unit(row, units, buildings):
	units = units or []
	row["_units"] = list(units)
	row["unit"] = ", ".join(units)
	row["building"] = ", ".join(sorted({buildings.get(u) or "" for u in units} - {""}))


def _residential(row, agreements):
	"""Same rule as VAT and KRA signing: the lease's Agreement Type decides, else the unit's
	category (property_management.is_residential via tims_integration)."""
	agreement = agreements.get(row.custom_lease) if row.custom_lease else None
	if agreement == "Residential Tenancy":
		return True
	if agreement == "Commercial Lease":
		return False
	from tims_integration.customization.sales_invoice import is_residential

	return is_residential(frappe.get_doc("Sales Invoice", row.name))


def _columns(multi_company, show_other=False):
	cur = lambda label, fieldname, width=120: {"label": label, "fieldname": fieldname, "fieldtype": "Currency", "width": width}
	# Same order as the managing agent's billing report the client's Finance follows
	cols = [
		{"label": _("Tenant Name"), "fieldname": "customer_name", "fieldtype": "Data", "width": 200},
		{"label": _("PIN Number"), "fieldname": "customer_pin", "fieldtype": "Data", "width": 120},
		{"label": _("Invoice Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 95},
		{"label": _("Invoice Number"), "fieldname": "invoice", "fieldtype": "Link", "options": "Sales Invoice", "width": 170},
		{"label": _("CU Number"), "fieldname": "cu_invoice", "fieldtype": "Data", "width": 190},
		{"label": _("Invoice Details"), "fieldname": "details", "fieldtype": "Data", "width": 190},
		cur(_("Rent"), RENT),
		cur(_("VAT on Rent"), RENT + "_vat", 110),
		cur(_("Service Charge"), SERVICE),
		cur(_("VAT on Service Charge"), SERVICE + "_vat", 110),
	]
	if show_other:
		cols += [cur(_("Other Charges"), OTHER), cur(_("VAT on Other Charges"), OTHER + "_vat", 110)]
	cols += [
		cur(_("Security Deposit"), "security_deposit"),
		cur(_("Net Amount"), "net_amount", 130),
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
		{"label": _("Security Deposits"), "value": flt(sum(r["security_deposit"] for r in data), 2), "datatype": "Currency", "indicator": "Grey"},
		{"label": _("Net Amount"), "value": flt(sum(r["net_amount"] for r in data), 2), "datatype": "Currency", "indicator": "Blue"},
	]


# ---------------------------------------------------------------------------
# Billing report download: the managing agent's layout the client's Finance asked
# for, on one sheet: a Managing Agent / Property / Period block (title case), the
# billing columns in capitals, then each property's tenants with a subtotal and a
# grand total.

BILLING_COLUMNS = [
	("TENANT NAME", "customer_name", 34), ("PIN NUMBER", "customer_pin", 14), ("INVOICE DATE", "posting_date", 12),
	("INVOICE NUMBER", "invoice", 22), ("CU NUMBER", "cu_invoice", 22), ("INVOICE DETAILS", "details", 26),
	("RENT", RENT, 14), ("VAT AMOUNT", RENT + "_vat", 13), ("SERVICE CHARGE", SERVICE, 14),
	("VAT AMOUNT", SERVICE + "_vat", 13), ("SECURITY DEPOSIT", "security_deposit", 14), ("NET AMOUNT", "net_amount", 15),
]
OTHER_COLUMNS = [("OTHER CHARGES", OTHER, 14), ("VAT AMOUNT", OTHER + "_vat", 13)]


@frappe.whitelist()
def download_billing_report(filters):
	"""Excel file of the report in the client's billing-report layout."""
	from io import BytesIO

	from openpyxl import Workbook
	from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
	from openpyxl.utils import get_column_letter

	if not frappe.get_doc("Report", "KRA VAT Report").is_permitted():
		frappe.throw(_("You are not permitted to run the KRA VAT Report"), frappe.PermissionError)
	filters = frappe._dict(frappe.parse_json(filters) or {})
	if not filters.get("company") or not filters.get("from_date") or not filters.get("to_date"):
		frappe.throw(_("Company, From Date and To Date are required"))
	filters.from_date, filters.to_date = getdate(filters.from_date), getdate(filters.to_date)
	data = get_rows(filters)[0]
	if not data:
		frappe.throw(_("Nothing to download for these filters"))

	period = _period_label(filters.from_date, filters.to_date)
	groups = defaultdict(list)
	for r in data:
		groups[r.get("building") or _("No Property")].append(r)
	show_other = any(r[OTHER] or r[OTHER + "_vat"] for r in data)
	columns = BILLING_COLUMNS[:10] + (OTHER_COLUMNS if show_other else []) + BILLING_COLUMNS[10:]
	last = len(columns)
	prop_label = filters.get("property") or (next(iter(groups)) if len(groups) == 1 else _("All Properties"))

	thin = Side(style="thin", color="000000")
	box = Border(left=thin, right=thin, top=thin, bottom=thin)
	grey = PatternFill("solid", fgColor="BFBFBF")
	light = PatternFill("solid", fgColor="F2F2F2")
	wb = Workbook()
	ws = wb.active
	ws.title = "Billing Report"

	info = [("Managing Agent", _managing_agent(data[0]["company"])), ("Property", prop_label), ("Period", period)]
	for i, (label, value) in enumerate(info, start=1):
		ws.cell(i, 1, label)
		ws.cell(i, 2, value or "")
		ws.merge_cells(start_row=i, start_column=2, end_row=i, end_column=last)
		ws.cell(i, 2).font = Font(bold=(label == "Period"))
		for c in range(1, last + 1):
			ws.cell(i, c).border = box
	head = len(info) + 2
	for c in range(1, last + 1):
		ws.cell(head - 1, c).border = box
	for c, (label, _f, width) in enumerate(columns, start=1):
		cell = ws.cell(head, c, label)
		cell.font = Font(bold=True, size=9)
		cell.fill = grey
		cell.border = box
		cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
		ws.column_dimensions[get_column_letter(c)].width = width
	ws.row_dimensions[head].height = 30

	def total_line(n, label, rows, fill=None):
		ws.cell(n, 1, label)
		for c in range(1, last + 1):
			cell = ws.cell(n, c)
			cell.border = box
			cell.font = Font(bold=True, size=9)
			if fill:
				cell.fill = fill
			if c > 6:
				# a value, not =SUM(): previewers (Mac Quick Look, mail apps) don't calculate formulas
				cell.value = flt(sum(flt(r.get(columns[c - 1][1])) for r in rows), 2)
				cell.number_format = "#,##0.00"

	n = head
	several = len(groups) > 1
	for building in sorted(groups):
		rows = groups[building]
		if several:
			n += 1
			ws.cell(n, 1, building).font = Font(bold=True, size=9)
			ws.merge_cells(start_row=n, start_column=1, end_row=n, end_column=last)
			for c in range(1, last + 1):
				ws.cell(n, c).border = box
				ws.cell(n, c).fill = light
		for r in rows:
			n += 1
			for c, (_l, field, _w) in enumerate(columns, start=1):
				value = r.get(field)
				if field == "posting_date" and value:
					value = getdate(value).strftime("%d/%m/%Y")
				cell = ws.cell(n, c, value)
				cell.border = box
				cell.font = Font(size=9)
				if c > 6:
					cell.number_format = "#,##0.00"
		if several:
			n += 1
			total_line(n, _("Total {0}").format(building), rows)
	n += 1
	total_line(n, _("GRAND TOTAL") if several else _("TOTAL"), data, grey if several else None)
	ws.freeze_panes = ws.cell(head + 1, 1)

	out = BytesIO()
	wb.save(out)
	frappe.response["filename"] = f"Billing Report {period}.xlsx".replace("/", "-")
	frappe.response["filecontent"] = out.getvalue()
	frappe.response["type"] = "binary"


def _period_label(from_date, to_date):
	"""November 2026, October-December 2026, or the two months with their years."""
	f, t = getdate(from_date), getdate(to_date)
	if (f.year, f.month) == (t.year, t.month):
		return f.strftime("%B %Y")
	if f.year == t.year:
		return f"{f.strftime('%B')}-{t.strftime('%B %Y')}"
	return f"{f.strftime('%B %Y')}-{t.strftime('%B %Y')}"


def _managing_agent(company):
	"""Managing Agent from the company's Property and Utility Settings, else the one
	on the Default Settings record, else the Default Settings record's own company
	(the managing company runs the default settings)."""
	doctype = "Property and Utility Settings"
	if not frappe.db.exists("DocType", doctype):
		return ""
	has_field = frappe.db.has_column(doctype, "managing_agent")
	agent = has_field and frappe.db.get_value(doctype, {"company": company}, "managing_agent")
	if not agent:
		default = frappe.db.get_value(doctype, {"is_default": 1},
			["company", "managing_agent"] if has_field else ["company", "company"], as_dict=True) or {}
		agent = default.get("managing_agent") or default.get("company")
	return frappe.db.get_value("Company", agent, "company_name") or agent or ""
