from base64 import b64encode
from io import BytesIO

import frappe
import qrcode


def _qr_png(url):
	qr = qrcode.QRCode(
		version=1,
		error_correction=qrcode.constants.ERROR_CORRECT_L,
		box_size=10,
		border=1,
	)
	qr.add_data(url)
	qr.make(fit=True)
	img = qr.make_image(fill_color="black", back_color="white")
	img_buffer = BytesIO()
	img.save(img_buffer, "PNG")
	return img_buffer.getvalue()


@frappe.whitelist(allow_guest=True)
def generate_qr_code(*args, **kwargs):
	"""Return a PNG QR code for the URL given in kwargs['url']."""
	frappe.response.filename = "qr_code"
	frappe.response.content_type = "image/png"
	frappe.response.filecontent = _qr_png(kwargs["url"])
	frappe.response.type = "download"
	frappe.response.display_content_as = "inline"


def get_tims_qr_data_uri(url):
	"""Jinja method: the QR code for ``url`` as a data URI, so print formats and PDFs
	embed it without fetching anything."""
	if not url:
		return ""
	return "data:image/png;base64," + b64encode(_qr_png(url)).decode()
