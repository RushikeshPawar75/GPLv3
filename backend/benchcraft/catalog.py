"""Versions and apps offered by the wizard. Branches and releases are read from Git (see gitrefs.py)."""

# Versions that can be installed, with the Python each one needs.
SUPPORTED = {"version-15": "3.12", "version-16": "3.14"}

VERSIONS = [
    {"id": "version-16", "label": "v16", "status": "Not yet tested"},
    {"id": "version-15", "label": "v15", "status": "Tested"},
    {"id": "version-14", "label": "v14", "status": "Coming later"},
    {"id": "version-13", "label": "v13", "status": "Coming later"},
    {"id": "version-12", "label": "v12", "status": "Coming later"},
    {"id": "develop", "label": "develop", "status": "Coming later"},
]
for _version in VERSIONS:
    _version["supported"] = _version["id"] in SUPPORTED


def _app(id, name, about, repo=None, requires=()):
    return {"id": id, "name": name, "about": about, "requires": list(requires),
            "url": f"https://github.com/{repo or 'frappe/' + id}.git"}


FRAPPE = _app("frappe", "Frappe Framework", "The base every app runs on")

APPS = [
    _app("erpnext", "ERPNext", "Accounting, stock, sales and buying"),
    _app("hrms", "HRMS", "Employees, leave and payroll", requires=["erpnext"]),
    _app("india_compliance", "India Compliance", "GST, e-invoice and e-waybill (Resilient Tech)",
         "resilient-tech/india-compliance", ["erpnext"]),
    _app("crm", "CRM", "Leads, deals and follow-ups"),
    _app("helpdesk", "Helpdesk", "Support tickets", requires=["telephony"]),
    _app("lms", "Learning", "Online courses", requires=["payments"]),
    _app("insights", "Insights", "Reports and dashboards"),
    _app("builder", "Builder", "Visual website builder"),
    _app("drive", "Drive", "File storage and sharing"),
    _app("writer", "Writer", "Documents", requires=["drive"]),
    _app("slides", "Slides", "Presentations"),
    _app("sheets", "Sheets", "Spreadsheets"),
    _app("gameplan", "Gameplan", "Team discussions"),
    _app("raven", "Raven", "Team chat (The Commit Company)", "The-Commit-Company/raven"),
    _app("meet", "Meet", "Video meetings"),
    _app("mail", "Mail", "Email"),
    _app("wiki", "Wiki", "Knowledge base"),
    _app("studio", "Studio", "Visual app builder"),
    _app("print_designer", "Print Designer", "Design print formats"),
    _app("payments", "Payments", "Payment gateways"),
    _app("telephony", "Telephony", "Phone call integration"),
    _app("webshop", "Webshop", "Online store", requires=["erpnext", "payments"]),
    _app("lending", "Lending", "Loan management", requires=["erpnext"]),
    _app("education", "Education", "Students, courses and fees", requires=["erpnext"]),
    _app("healthcare", "Healthcare", "Patients and clinics (Marley Health)", "earthians/marley", ["erpnext"]),
    _app("agriculture", "Agriculture", "Crops and land", requires=["erpnext"]),
    _app("non_profit", "Non Profit", "Members and donations", requires=["erpnext"]),
    _app("hospitality", "Hospitality", "Hotels and restaurants", requires=["erpnext"]),
    _app("ecommerce_integrations", "Ecommerce Integrations", "Shopify, Amazon and others", requires=["erpnext"]),
]
