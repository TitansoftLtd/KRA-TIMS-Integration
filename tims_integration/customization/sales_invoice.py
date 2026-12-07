import json
import urllib
from datetime import datetime

import frappe
import requests

logger = frappe.logger("tims_integration", allow_site=True, file_count=50)

from tims_integration.kra_tims_integration.doctype.tims_settings.tims_settings import get_tims_settings

# Device paths appended to Base URL. +1 is item price inclusive of VAT, +2 is exclusive.
DEVICE_PATHS = {
	("invoice", "inclusive"): "/api/sign?invoice+1",
	("invoice", "exclusive"): "/api/sign?invoice+2",
	("debit_note", "inclusive"): "/api/sign?debit-note+1",
	("debit_note", "exclusive"): "/api/sign?debit-note+2",
	("credit_note", "inclusive"): "/api/sign?credit-note+1",
	("credit_note", "exclusive"): "/api/sign?credit-note+2",
}


def before_save(doc, event):
	"""Clear TIMS fields when saving a new Sales Invoice for the first time."""
	if not doc.is_new():
		return

	# A credit / debit note is made by copying the signed original: it must not
	# inherit "signed" (that hides Sign with KRA) or the original's CU numbers.
	doc.custom_invoice_signed = 0
	doc.custom_cu_invoice_number = None
	doc.custom_kra_device_logs_table = []
	doc.custom_cu_serial_number = None
	doc.custom_cu_signed_on = None
	doc.custom_verify_url = None
	doc.custom_qr_code = None


def set_needs_signing(doc, event=None):
	"""validate: mark invoices KRA must sign (company on TIMS, dated from its start)."""
	from tims_integration.kra_tims_integration.doctype.tims_settings.tims_settings import needs_signing

	if is_opening(doc) or is_residential(doc):
		doc.custom_needs_kra_signing = 0
		return
	doc.custom_needs_kra_signing = 1 if needs_signing(doc.company, doc.posting_date) else 0


def is_residential(doc):
	"""Residential tenancy invoices carry no VAT and are not signed with KRA (user,
	2026-11-19). The rule lives in property_management (lease Agreement Type, else
	the unit's category); without that app nothing counts as residential."""
	try:
		from property_management.property_management.customizations.sales_invoice import (
			is_residential as pm_is_residential,
		)
	except ImportError:
		return False
	return bool(pm_is_residential(doc))


def is_opening(doc):
	"""Opening invoices carry balances brought forward from before go-live; they
	were (or should have been) fiscalised by the previous system, so KRA must not
	sign them again."""
	return doc.get("is_opening") == "Yes"


def on_submit(doc, event):
	if is_opening(doc) or is_residential(doc):
		return
	settings = get_tims_settings(doc.company)
	if settings and settings.get("signing_method") == "Manual":
		return  # signed on a Type A device; details keyed in with "Enter KRA Details"
	if settings and not settings.get("sign_automatically"):
		return  # signed from the invoice with "Sign with KRA"
	invoice_event(doc)


def on_cancel(doc, event):
	if doc.custom_invoice_signed == 1:
		frappe.throw(
			"Error: This Invoice is already submitted to KRA. Please Create a Credit Note Instead"
		)


def invoice_event(doc):
	"""Sign the invoice with the TIMS / KRA device."""
	logger.info("Signing Invoice ===================================================================")

	tax_settings = get_tims_settings(doc.company)
	if not tax_settings or not tax_settings.enable_tax_integration:
		return {"success": False, "message": f"Error: Tax integration is not enabled for {doc.company}"}

	kra = KRA(doc, tax_settings)

	if doc.custom_exempted_customer:
		tax_total = 0.0
	else:
		tax_total = doc.base_total_taxes_and_charges

	items_list = []
	for item in doc.items:
		if doc.custom_exempted_customer:
			hscode = doc.custom_exception_hs_code or ""
		else:
			hscode = item.custom_hscode or ""

		item_desc = ""
		item_desc += hscode + " "
		item_desc += remove_unwanted_characters(str(item.item_name)) + " "
		item_desc += str(item.qty) + " "
		item_desc += str(item.base_rate) + " "
		item_desc += str(item.base_amount)
		items_list.append(item_desc)

	payload = {
		"invoice_date": format_date(doc.posting_date),
		"invoice_number": doc.name,
		# The buyer's KRA PIN: the TIMS tab's own field if filled, else the invoice's
		# KRA PIN (tax_id, fetched from the Customer). Sending it blank signs a B2B
		# invoice with no buyer PIN, which the customer cannot claim input VAT on.
		"customer_pin": (doc.custom_customer_tax_id or doc.tax_id
			or frappe.db.get_value("Customer", doc.customer, "tax_id") or "").strip(),
		"customer_exid": "",
		"grand_total": str(doc.base_grand_total),
		"net_subtotal": str(doc.base_net_total),
		"tax_total": str(tax_total),
		"rel_doc_number": "",
		"items_list": items_list,
	}

	return kra.main_method("sales_invoice", payload)


def related_cu_invoice_number(doc):
	"""The CU Invoice Number of the invoice a credit / debit note is raised against
	(TIMS rel_doc_number). Older notes carried a copy of it on themselves."""
	original = doc.get("return_against")
	number = frappe.db.get_value("Sales Invoice", original, "custom_cu_invoice_number") if original else None
	return number or doc.get("custom_cu_invoice_number") or ""


def remove_unwanted_characters(text):
	unwanted_characters = ['"', "'", "/", "\\"]
	for char in unwanted_characters:
		text = text.replace(char, "")
	return text


@frappe.whitelist()
def retry_invoice_signing(*args, **kwargs):
	invoice_name = kwargs.get("invoice_name")
	doc = frappe.get_doc("Sales Invoice", invoice_name)

	if doc.docstatus != 1:
		return {"success": False, "error": "Error: You can only retry signing submitted invoices"}
	if is_opening(doc):
		return {"success": False, "error": "Error: Opening invoices are not signed with KRA"}
	if is_residential(doc):
		return {"success": False, "error": "Error: Residential tenancy invoices are not signed with KRA"}
	if doc.get("custom_invoice_signed"):
		return {"success": False, "error": "Error: This invoice is already signed by KRA"}
	settings = get_tims_settings(doc.company)
	if settings and settings.get("signing_method") == "Manual":
		return {
			"success": False,
			"error": "Error: {0} signs on a Type A device. Use Enter KRA Details.".format(doc.company),
		}

	return invoice_event(doc)


# --- Manual signing (Type A device outside ERPNext) -----------------------------

KRA_VERIFY_URL = "https://itax.kra.go.ke/KRA-Portal/invoiceChk.htm?actionCode=loadPage&invoiceNo={0}"
# Only Accounts Managers key in or correct KRA details (user, 2026-11-19).
KRA_DETAIL_ROLES = ("Accounts Manager",)


@frappe.whitelist()
def get_kra_mode(company: str) -> dict:
	"""How the company's invoices are signed, for the invoice buttons."""
	settings = get_tims_settings(company)
	if not settings or not settings.enable_tax_integration:
		return {"enabled": False}
	return {
		"enabled": True,
		"method": settings.get("signing_method") or "Device",
		"can_enter": bool(set(frappe.get_roles()) & set(KRA_DETAIL_ROLES)),
	}


def _clean(value):
	return (value or "").strip().replace(" ", "")


@frappe.whitelist()
def record_kra_details(
	invoice_name: str,
	cu_invoice_number: str,
	cu_serial_number: str,
	signed_on: str,
	correction: int = 0,
	reason: str | None = None,
) -> dict:
	"""Store the CU details of an invoice signed on a Type A device, and log who keyed them in."""
	from frappe import _

	frappe.only_for(KRA_DETAIL_ROLES)
	correction = int(correction or 0)
	doc = frappe.get_doc("Sales Invoice", invoice_name)
	doc.check_permission("read")

	if doc.docstatus != 1:
		frappe.throw(_("Submit the invoice before entering its KRA details."))
	if is_opening(doc):
		frappe.throw(_("Opening invoices are not signed with KRA."))
	if is_residential(doc):
		frappe.throw(_("Residential tenancy invoices are not signed with KRA."))
	settings = get_tims_settings(doc.company)
	if not settings or not settings.enable_tax_integration or settings.get("signing_method") != "Manual":
		frappe.throw(
			_("{0} is not set to manual KRA signing (TIMS Settings > Signing Method).").format(doc.company)
		)
	if doc.get("custom_invoice_signed") and not correction:
		frappe.throw(_("KRA details are already recorded on {0}. Use Correct KRA Details.").format(doc.name))
	if correction and not doc.get("custom_invoice_signed"):
		frappe.throw(_("{0} has no KRA details to correct yet.").format(doc.name))
	if correction and not (reason or "").strip():
		frappe.throw(_("Give a reason for the correction."))

	cu_no, serial = _clean(cu_invoice_number), _clean(cu_serial_number).upper()
	if not cu_no.isalnum() or not 8 <= len(cu_no) <= 40:
		frappe.throw(_("CU Invoice No. must be 8 to 40 letters or digits, as printed on the KRA receipt."))
	if not serial.isalnum() or not 8 <= len(serial) <= 40:
		frappe.throw(_("CU Serial No. must be 8 to 40 letters or digits, as printed on the KRA receipt."))
	dup = frappe.db.get_value(
		"Sales Invoice",
		{"custom_cu_invoice_number": cu_no, "docstatus": 1, "name": ["!=", doc.name]},
		"name",
	)
	if dup:
		frappe.throw(_("CU Invoice No. {0} is already recorded on {1}.").format(cu_no, dup))
	when = frappe.utils.get_datetime(signed_on)
	if when.date() < frappe.utils.getdate(doc.posting_date):
		frappe.throw(
			_("The signing date cannot be before the invoice date ({0}).").format(
				frappe.utils.formatdate(doc.posting_date)
			)
		)
	if when > frappe.utils.add_to_date(frappe.utils.now_datetime(), minutes=10):
		frappe.throw(_("The signing date cannot be in the future."))

	before = {
		"cu_invoice_number": doc.get("custom_cu_invoice_number"),
		"cu_serial_number": doc.get("custom_cu_serial_number"),
		"signed_on": str(doc.get("custom_cu_signed_on") or ""),
	}
	verify = KRA_VERIFY_URL.format(cu_no)
	doc.custom_invoice_signed = 1
	doc.custom_cu_invoice_number = cu_no
	doc.custom_cu_serial_number = serial
	doc.custom_cu_signed_on = when
	doc.custom_verify_url = verify
	doc.custom_qr_code = generate_qr_code_link(verify, doc.company)
	who = frappe.utils.get_fullname(frappe.session.user)
	if correction:
		summary = "KRA details corrected by {0}: {1}".format(who, reason.strip())
	else:
		summary = "Signed on Type A device; KRA details entered by {0}".format(who)
	append_device_log(
		doc,
		"Successful",
		summary,
		"Manual entry",
		{"previous": before} if correction else None,
		"",
		json.dumps({"cu_invoice_number": cu_no, "cu_serial_number": serial, "signed_on": str(when)}),
	)
	doc.save()
	return {"success": True, "cu_invoice_number": cu_no}


def add_kra_details_to_invoice(
	doc, response, other_response=False, request_url=None, request_body=None
):
	"""Apply a device attempt to the invoice and store one KRA Device Logs row."""
	logger.info("Processing KRA response for invoice: %s", doc.name)
	parsed_response = {"successful": False, "success": False, "error": None, "data": None}
	response_status_code = ""
	response_body = ""

	try:
		if other_response:
			parsed_response["error"] = str(response)
			response_body = str(response)
		elif not hasattr(response, "status_code"):
			parsed_response["error"] = "Invalid response object"
			response_body = str(response)
			logger.error("Invalid response object received: %s", str(response))
		else:
			response_status_code = str(response.status_code)
			response_body = response.text or ""
			if response.status_code == 200:
				try:
					response_data = response.text.replace("\\", "")
					response_hash = json.loads(response_data)
					logger.debug("Successfully parsed response: %s", response_hash)

					doc.custom_invoice_signed = 1
					serial, signed_on = split_cu_serial(response_hash.get("cu_serial_number", ""))
					doc.custom_cu_serial_number = serial
					doc.custom_cu_signed_on = signed_on
					doc.custom_cu_invoice_number = response_hash.get("cu_invoice_number", "")
					doc.custom_verify_url = response_hash.get("verify_url", "")
					if response_hash.get("verify_url"):
						doc.custom_qr_code = generate_qr_code_link(response_hash["verify_url"], doc.company)

					parsed_response.update({"successful": True, "success": True, "data": response_hash})
				except json.JSONDecodeError as e:
					error_msg = f"Failed to parse JSON response: {e!s}"
					logger.error("%s. Response text: %s", error_msg, response.text)
					parsed_response["error"] = error_msg
			else:
				error_msg = f"Error posting to device. Status code: {response.status_code}"
				logger.error("%s. Response: %s", error_msg, response.text)
				parsed_response["error"] = error_msg

		status = "Successful" if parsed_response["successful"] else "Failed"
		if parsed_response["successful"]:
			summary = (
				(parsed_response.get("data") or {}).get("description") or "Successfully signed invoice"
			)
		else:
			summary = parsed_response.get("error") or "Failed"

		append_device_log(
			doc,
			status,
			summary,
			request_url,
			request_body,
			response_status_code,
			response_body,
		)
		doc.save()
		frappe.db.commit()
		logger.info("Updated invoice %s with KRA details. Status: %s", doc.name, status)

		frappe.msgprint(summary)
		return parsed_response
	except Exception as e:
		error_msg = f"Unexpected error processing KRA response: {e!s}"
		logger.error(error_msg, exc_info=True)
		try:
			append_device_log(
				doc,
				"Failed",
				error_msg,
				request_url,
				request_body,
				response_status_code,
				response_body or error_msg,
			)
			doc.save()
			frappe.db.commit()
			frappe.msgprint(error_msg)
		except Exception as save_error:
			error_msg = f"Failed to save error log to invoice: {save_error!s}"
			logger.error(error_msg, exc_info=True)
			frappe.msgprint(error_msg)
		return {"successful": False, "success": False, "error": error_msg}


def append_device_log(doc, status, summary, request_url, request_body, response_status_code, response_body):
	doc.append(
		"custom_kra_device_logs_table",
		{
			"datetime": frappe.utils.now(),
			"status": status,
			"logs": summary,
			"request_url": request_url or "",
			"request_body": format_request_body(request_body),
			"response_status_code": response_status_code or "",
			"response_body": response_body or "",
		},
	)


def format_request_body(request_body):
	if request_body is None:
		return ""
	if isinstance(request_body, str):
		return request_body
	return json.dumps(request_body, indent=2, default=str)


class KRA:
	def __init__(self, doc, tax_settings):
		self.kra_pin = get_company_kra_pin(doc, tax_settings)
		self.base_url = tax_settings.base_url
		self.access_token = tax_settings.get_password("access_token")
		self.sel_currency = get_company_currency(doc)
		self.doc = doc

	def define_url(self):
		return join_base_url(self.base_url, device_path_for(self.doc))

	def generate_payload(
		self,
		invoice_date,
		invoice_number,
		grand_total,
		net_subtotal,
		tax_total,
		items_list,
		customer_pin,
	):
		base_params = {
			"invoice_date": invoice_date,
			"invoice_number": invoice_number,
			"invoice_pin": self.kra_pin,
			"customer_pin": customer_pin,
			"customer_exid": "",
			"grand_total": grand_total,
			"net_subtotal": net_subtotal,
			"tax_total": tax_total,
			"net_discount_total": "0",
			"sel_currency": self.sel_currency,
			"items_list": items_list,
		}
		if self.doc.is_return or self.doc.get("is_debit_note"):
			base_params["rel_doc_number"] = related_cu_invoice_number(self.doc)
		else:
			base_params["rel_doc_number"] = ""
		self.invoice_params = base_params

	def post_invoice(self):
		request_url = self.define_url()
		request_body = self.invoice_params
		logger.info("POST %s", request_url)
		logger.info("Payload: %s", format_request_body(request_body))

		headers = {
			"Content-Type": "application/json",
			"Authorization": "Basic {}".format(self.access_token),
		}

		try:
			response = requests.post(
				request_url,
				json=request_body,
				headers=headers,
				timeout=(10, 30),
			)
			logger.info("Response %s: %s", response.status_code, response.text)
			return add_kra_details_to_invoice(
				self.doc,
				response,
				request_url=request_url,
				request_body=request_body,
			)
		except requests.exceptions.ConnectionError as e:
			error_msg = f"Connection Error: Failed to connect to KRA server - {e!s}"
		except requests.exceptions.Timeout as e:
			error_msg = f"Timeout Error: Request timed out - {e!s}"
		except requests.exceptions.RequestException as e:
			error_msg = f"Request Error: {e!s}"
		except Exception as e:
			error_msg = f"Unexpected Error: {e!s}"

		logger.error(error_msg)
		return add_kra_details_to_invoice(
			self.doc,
			error_msg,
			other_response=True,
			request_url=request_url,
			request_body=request_body,
		)

	def main_method(self, request_type, params):
		if request_type != "sales_invoice":
			return None

		self.params = params
		invoice_date = self.params["invoice_date"]
		invoice_number = self.params["invoice_number"]
		grand_total = self.params["grand_total"]
		net_subtotal = self.params["net_subtotal"]
		tax_total = self.params["tax_total"]
		items_list = self.params["items_list"]
		customer_pin = self.params["customer_pin"]

		# Align tiny VAT rounding drift to 16% when difference is between 0.1 and 1
		expected_grand_total = round(float(net_subtotal) * 1.16, 2)
		grand_total_diff = abs(float(grand_total) - float(expected_grand_total))
		if grand_total != expected_grand_total:
			if grand_total_diff > 0.1 and grand_total_diff < 1:
				grand_total = str(expected_grand_total)
				tax_total = str(round((expected_grand_total - float(net_subtotal)), 2))

		self.generate_payload(
			invoice_date,
			invoice_number,
			grand_total,
			net_subtotal,
			tax_total,
			items_list,
			customer_pin,
		)
		return self.post_invoice()


def get_company_kra_pin(doc, tax_settings=None):
	"""The seller's KRA PIN, read from the Company record."""
	if not doc.company:
		frappe.throw("Sales Invoice has no Company. A Company KRA PIN is required to sign with TIMS.")

	tax_id = frappe.db.get_value("Company", doc.company, "tax_id")
	if not tax_id:
		frappe.throw(
			f"Company {doc.company} has no KRA PIN. Set KRA PIN on the Company before signing with TIMS."
		)
	return tax_id


def device_path_for(doc):
	"""Pick the TIMS sign path for this invoice, debit note, or credit note."""
	if doc.is_return:
		kind = "credit_note"
	elif doc.get("is_debit_note"):
		kind = "debit_note"
	else:
		kind = "invoice"
	vat = "inclusive" if prices_include_vat(doc) else "exclusive"
	return DEVICE_PATHS[(kind, vat)]


def prices_include_vat(doc):
	"""Inclusive when a tax row is included in the item rate. Otherwise exclusive."""
	return any(tax.get("included_in_print_rate") for tax in (doc.taxes or []))


def join_base_url(base, path):
	"""Join the device root and a sign path with a single slash."""
	base = (base or "").strip()
	path = (path or "").strip()
	if not base:
		frappe.throw("Set Base URL on the company's TIMS Settings before signing with TIMS.")
	if not path:
		frappe.throw("TIMS sign path is missing.")
	return f"{base.rstrip('/')}/{path.lstrip('/')}"


def get_company_currency(doc):
	"""TIMS amounts are company-base, so the currency is Company.default_currency."""
	if not doc.company:
		frappe.throw(
			"Sales Invoice has no Company. A Company default currency is required to sign with TIMS."
		)

	currency = frappe.db.get_value("Company", doc.company, "default_currency")
	if not currency:
		frappe.throw(
			f"Company {doc.company} has no default currency. Set it on the Company before signing with TIMS."
		)
	return currency


def format_date(date_string):
	if type(date_string) == str:
		date_object = datetime.strptime(date_string, "%Y-%m-%d")
		return date_object.strftime("%d_%m_%Y")
	return date_string.strftime("%d_%m_%Y")


def split_cu_serial(value):
	"""KRA returns the control unit serial with the signing time after it,
	"KRAMW009202108008133 06.11.2026 17:13:59". Returns (serial, signing datetime or None)."""
	value = (value or "").strip()
	serial, _sep, rest = value.partition(" ")
	try:
		return serial, datetime.strptime(rest.strip(), "%d.%m.%Y %H:%M:%S") if rest.strip() else None
	except ValueError:
		return value, None


def generate_qr_code_link(url, company=None):
	tax_settings = get_tims_settings(company)
	base_url = tax_settings.qr_code_endpoint if tax_settings else None
	if not base_url:
		return None
	encoded_url = urllib.parse.quote(url, safe="")
	return f"{base_url}?url={encoded_url}"
