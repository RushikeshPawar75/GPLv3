"""Versions and apps offered by the wizard. Branches and releases are read from Git (see gitrefs.py)."""

# The Python and Node.js each version is installed with. "wheels" are old packages that
# uv cannot unpack, so pip builds them first. "packages" are added to the finished bench:
# old releases import pkg_resources, which newer setuptools no longer includes.
TOOLCHAINS = {
    "version-13": {"python": "3.9", "node": 14, "wheels": ["pypdf2==1.26.0"],
                   "packages": ["setuptools<81"]},
    "version-14": {"python": "3.10", "node": 16},
    "version-15": {"python": "3.12", "node": 24},
    "version-16": {"python": "3.14", "node": 24},
    "develop": {"python": "3.14", "node": 24},
}
# Version 12 insists on MariaDB settings that were removed before the MariaDB in Ubuntu 22.04.
UNAVAILABLE = {"version-12"}
# Only versions that passed a full installation in a clean Ubuntu are marked as tested.
TESTED = {"version-13", "version-14", "version-15", "version-16", "develop"}
END_OF_LIFE = {"version-12", "version-13"}

VERSIONS = [
    {"id": v, "label": v.replace("version-", "v"), "supported": v not in UNAVAILABLE,
     "status": "Needs an older Ubuntu" if v in UNAVAILABLE else "Tested · end of life" if v in TESTED & END_OF_LIFE
     else "Tested · changes daily" if v == "develop" else "Tested" if v in TESTED else "Not yet tested"}
    for v in ("version-16", "version-15", "version-14", "version-13", "version-12", "develop")
]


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
