from io import BytesIO

import frappe
import qrcode


@frappe.whitelist(allow_guest=True)
def generate_qr_code(*args, **kwargs):
	"""Return a PNG QR code for the URL given in kwargs['url']."""
	qr = qrcode.QRCode(
		version=1,
		error_correction=qrcode.constants.ERROR_CORRECT_L,
		box_size=10,
		border=1,
	)
	qr.add_data(kwargs["url"])
	qr.make(fit=True)
	img = qr.make_image(fill_color="black", back_color="white")

	img_buffer = BytesIO()
	img.save(img_buffer, "PNG")
	img_buffer.seek(0)

	frappe.response.filename = "qr_code"
	frappe.response.content_type = "image/png"
	frappe.response.filecontent = img_buffer.read()
	frappe.response.type = "download"
	frappe.response.display_content_as = "inline"
