app_name = "tims_integration"
app_title = "KRA TIMS Integration"
app_publisher = "Titansoft Limited"
app_description = "KRA TIMS Device"
app_email = "nkubitudouglas@gmail.com"
app_license = "gpl-3.0"
app_logo_url = "/assets/tims_integration/images/kra-logo.png"

# Apps
# ------------------

required_apps = ["erpnext"]

# Each item in the list is shown as an app on the Apps screen / switcher.
add_to_apps_screen = [
	{
		"name": "tims_integration",
		"logo": "/assets/tims_integration/images/kra-logo.png",
		"title": "TIMS",
		"route": "/app/tims-settings",
		"has_permission": "tims_integration.utils.app_permission.check_app_permission",
	}
]

# The dock, the rail down the left of the desk, is a document rather than a hook. Author it in
# Manage Dock on a developer-mode site and press Export to App, and it is written to
# `tims_integration/dock/tims_integration/tims_integration.json` for git to carry. An app that ships none has no
# rail: its sidebar gets a switcher in the header instead.
#
# A companion app, one that extends a host app rather than standing on its own, says so with
# `mount_on` on that same record, and its entries are appended to the host's rail. Mounting keeps
# the companion off the apps screen, so it takes precedence over any add_to_apps_screen above.

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/tims_integration/css/tims_integration.css"
# app_include_js = "/assets/tims_integration/js/tims_integration.js"

# include js, css files in header of web template
# web_include_css = "/assets/tims_integration/css/tims_integration.css"
# web_include_js = "/assets/tims_integration/js/tims_integration.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "tims_integration/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
doctype_js = {"Sales Invoice": "public/js/sales_invoice.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_kanban_js = {"doctype" : "public/js/doctype_kanban.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "tims_integration/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "tims_integration.utils.jinja_methods",
# 	"filters": "tims_integration.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "tims_integration.install.before_install"
# after_install = "tims_integration.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "tims_integration.uninstall.before_uninstall"
# after_uninstall = "tims_integration.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "tims_integration.utils.before_app_install"
# after_app_install = "tims_integration.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "tims_integration.utils.before_app_uninstall"
# after_app_uninstall = "tims_integration.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "tims_integration.build.after_build"

# To hook into the build process of other apps
# The list of apps being built is passed as an argument

# after_app_build = "tims_integration.build.after_app_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "tims_integration.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["tims_integration.search.awesomebar_results"]

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events

doc_events = {
	"Company": {
		"on_update": "tims_integration.kra_tims_integration.doctype.tims_settings.tims_settings.sync_company_kra_pin",
	},
	"Sales Invoice": {
		"before_save": "tims_integration.customization.sales_invoice.before_save",
		"validate": "tims_integration.customization.sales_invoice.set_needs_signing",
		"on_submit": "tims_integration.customization.sales_invoice.on_submit",
		"before_cancel": "tims_integration.customization.sales_invoice.on_cancel",
	}
}

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"tims_integration.tasks.all"
# 	],
# 	"daily": [
# 		"tims_integration.tasks.daily"
# 	],
# 	"hourly": [
# 		"tims_integration.tasks.hourly"
# 	],
# 	"weekly": [
# 		"tims_integration.tasks.weekly"
# 	],
# 	"monthly": [
# 		"tims_integration.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "tims_integration.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "tims_integration.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "tims_integration.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "tims_integration.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["tims_integration.utils.before_request"]
# after_request = ["tims_integration.utils.after_request"]

# Job Events
# ----------
# before_job = ["tims_integration.utils.before_job"]
# after_job = ["tims_integration.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"tims_integration.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []

# Fixtures
# --------
fixtures = [
	{
		"dt": "Custom Field",
		"filters": {"module": ["in", ["KRA TIMS Integration"]]},
	},
]

