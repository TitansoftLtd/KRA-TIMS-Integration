# Copyright (c) 2025, Titansoft Limited and contributors
# For license information, please see license.txt

"""TIMS device settings, one record per Company (named after it)."""

import frappe
from frappe import _
from frappe.model.document import Document

DOCTYPE = "TIMS Settings"


class TIMSSettings(Document):
	def validate(self):
		# Read-only copy of the Company's KRA PIN, kept in step on every save.
		self.company_tax_id = frappe.db.get_value("Company", self.company, "tax_id")
		if not self.enable_tax_integration:
			return
		# Signing starts the day integration is switched on, unless set otherwise.
		if not self.signing_start_date:
			self.signing_start_date = frappe.utils.today()

		missing = []
		if not (self.company_tax_id or "").strip():
			missing.append(_("Company KRA PIN"))
		if self.signing_method == "Manual":
			# Signed on a Type A device outside ERPNext: no device address or token,
			# and nothing is ever sent automatically.
			self.sign_automatically = 0
			if missing:
				frappe.throw(_("Enable Tax Integration requires {0}.").format(", ".join(missing)), title=_("Missing Fields"))
			return
		if not (self.base_url or "").strip():
			missing.append(_("Base URL"))
		if not self.get_password("access_token", raise_exception=False):
			missing.append(_("Access Token"))

		if missing:
			frappe.throw(
				_("Enable Tax Integration requires {0}.").format(", ".join(missing)),
				title=_("Missing Fields"),
			)


	def on_update(self):
		# Re-mark the company's invoices when the switch or the start date changes, so
		# "Awaiting Signing" lists exactly those KRA still has to sign.
		if self.has_value_changed("enable_tax_integration") or self.has_value_changed("signing_start_date"):
			mark_company_invoices(self.company)


def needs_signing(company, posting_date):
	"""Whether an invoice of ``company`` dated ``posting_date`` must be signed by KRA."""
	s = get_tims_settings(company)
	if not s or not s.enable_tax_integration or not s.signing_start_date or not posting_date:
		return False
	return frappe.utils.getdate(posting_date) >= frappe.utils.getdate(s.signing_start_date)


def mark_company_invoices(company):
	"""Set Needs KRA Signing on every invoice of the company from its start date."""
	s = get_tims_settings(company)
	start = s.signing_start_date if (s and s.enable_tax_integration) else None
	frappe.db.sql(
		"""update `tabSales Invoice` set custom_needs_kra_signing =
			case when %(start)s is not null and posting_date >= %(start)s and ifnull(is_opening, 'No') != 'Yes'
			then 1 else 0 end
		where company = %(company)s and docstatus < 2""",
		{"company": company, "start": start},
	)
	unflag_residential(company)


def unflag_residential(company=None):
	"""Residential tenancy invoices are never signed: clear the flag the date rule set."""
	from tims_integration.customization.sales_invoice import is_residential

	filters = {"custom_needs_kra_signing": 1, "custom_invoice_signed": 0, "docstatus": ["<", 2]}
	if company:
		filters["company"] = company
	n = 0
	for name in frappe.get_all("Sales Invoice", filters=filters, pluck="name"):
		if is_residential(frappe.get_doc("Sales Invoice", name)):
			frappe.db.set_value("Sales Invoice", name, "custom_needs_kra_signing", 0, update_modified=False)
			n += 1
	return n


def is_manual(company):
	"""True when the company signs on a Type A device and keys the KRA details in."""
	s = get_tims_settings(company)
	return bool(s and s.enable_tax_integration and s.get("signing_method") == "Manual")


def get_tims_settings(company):
	"""The company's TIMS Settings, or None when it has none."""
	if company and frappe.db.exists(DOCTYPE, company):
		return frappe.get_cached_doc(DOCTYPE, company)
	return None


def sync_company_kra_pin(company, method=None):
	"""Company.on_update: keep the read-only KRA PIN on its TIMS Settings in step."""
	if frappe.db.exists(DOCTYPE, company.name) and company.has_value_changed("tax_id"):
		frappe.db.set_value(DOCTYPE, company.name, "company_tax_id", company.tax_id)


@frappe.whitelist()
def test_connection(company: str) -> dict:
	"""Check the TIMS setup without signing anything (every signing is a real
	KRA fiscal record): required fields, whether the device answers at the Base
	URL and how fast, and the company's last signing attempt. The device has no
	status call, so the access token itself is only proven by a signing."""
	import time

	import requests

	frappe.only_for(("System Manager", "Accounts Manager"))
	s = get_tims_settings(company)
	if not s:
		frappe.throw(_("No TIMS Settings for {0}.").format(company))
	if s.get("signing_method") == "Manual":
		frappe.throw(
			_("{0} signs on a Type A device outside ERPNext (Signing Method: Manual), so there is no device connection to test.").format(company)
		)

	checks = []

	def add(ok, label, detail=""):
		checks.append({"ok": ok, "label": label, "detail": detail})

	pin = (frappe.db.get_value("Company", company, "tax_id") or "").strip()
	add(bool(pin), _("Company KRA PIN"), pin or _("missing on the Company"))
	add(bool(s.enable_tax_integration), _("Tax integration enabled"))
	token = s.get_password("access_token", raise_exception=False)
	add(bool(token), _("Access token saved"))
	url = (s.base_url or "").strip()
	add(bool(url), _("Base URL"), url or _("missing"))

	reach = {}
	if url:
		started = time.monotonic()
		try:
			r = requests.get(url, headers={"Authorization": f"Basic {token or ''}"}, timeout=(10, 15))
			secs = time.monotonic() - started
			reach = {"seconds": round(secs, 1), "status": str(r.status_code)}
			# any HTTP answer, even the device's own "404 Not Found", means it is up
			add(True, _("Device reachable"), _("answered HTTP {0} in {1:.1f} s").format(r.status_code, secs))
		except requests.exceptions.Timeout:
			reach = {"seconds": round(time.monotonic() - started, 1), "status": "timeout"}
			add(False, _("Device reachable"), _("no answer within 25 s"))
		except requests.exceptions.ConnectionError as e:
			reach = {"seconds": round(time.monotonic() - started, 1), "status": "no connection"}
			add(False, _("Device reachable"), _("cannot connect: {0}").format(str(e)[:160]))

	last = frappe.db.sql(
		"""select l.datetime, l.status, l.response_status_code, l.logs, l.parent
		from `tabKRA Device Logs` l join `tabSales Invoice` si on si.name = l.parent
		where l.parenttype = 'Sales Invoice' and si.company = %s
		order by l.datetime desc limit 1""",
		company, as_dict=True,
	)
	signed = frappe.db.sql(
		"""select max(custom_cu_signed_on) from `tabSales Invoice`
		where company = %s and custom_invoice_signed = 1""", company)[0][0]
	ok = all(c["ok"] for c in checks)
	_log_test(s, ok, checks, reach)
	return {
		"checks": checks,
		"ok": ok,
		"last_attempt": last[0] if last else None,
		"last_signed_on": signed,
	}


KEEP_TESTS = 50


def _log_test(settings, ok, checks, reach):
	"""Keep a row per test on the Connection Test tab (newest first, last 50)."""
	row = frappe.get_doc({
		"doctype": "TIMS Connection Test",
		"parent": settings.name, "parenttype": "TIMS Settings", "parentfield": "connection_tests",
		"idx": 0,
		"tested_on": frappe.utils.now_datetime(),
		"tested_by": frappe.session.user,
		"result": "Passed" if ok else "Failed",
		"response_seconds": reach.get("seconds"),
		"http_status": reach.get("status"),
		"details": "; ".join(
			f"{c['label']}: {c['detail']}" if c["detail"] else c["label"]
			for c in checks if not c["ok"]
		) or (_("Device answered") + (f" in {reach['seconds']:.1f} s" if reach.get("seconds") is not None else "")),
	})
	row.db_insert()
	rows = frappe.get_all("TIMS Connection Test", filters={"parent": settings.name, "parenttype": "TIMS Settings"},
		fields=["name"], order_by="tested_on desc")
	for i, r in enumerate(rows, start=1):
		if i > KEEP_TESTS:
			frappe.db.delete("TIMS Connection Test", r.name)
		else:
			frappe.db.set_value("TIMS Connection Test", r.name, "idx", i, update_modified=False)
