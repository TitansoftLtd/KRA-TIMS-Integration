import frappe


def check_app_permission():
	"""Gate for ``add_to_apps_screen``. TIMS is a desk app: it must be hidden from
	portal (website) users - suppliers, tenants, client staff. If it shows for
	them, Frappe's get_default_path() returns /desk and overrides their portal
	home page at login (they land on "Not Permitted"). Staff see it when they can
	read TIMS Settings. Mirrors property_management's has_desk_app_access: hide
	only from website users, since some staff logins have an empty user_type."""
	user = frappe.session.user
	if user == "Administrator":
		return True
	if user == "Guest":
		return False
	try:
		from frappe.utils.user import is_website_user

		if is_website_user():
			return False
	except Exception:
		pass
	return bool(frappe.has_permission("TIMS Settings", "read", user=user))
