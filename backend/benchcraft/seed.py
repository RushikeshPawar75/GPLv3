"""Run inside the new bench: complete ERPNext's setup wizard and add demo data."""

import json
import os
from datetime import date

import frappe

values = json.loads(os.environ["BC_SEED"])
frappe.init(site=values["site"], sites_path=".")
frappe.connect()
frappe.set_user("Administrator")
try:
    from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

    company = values["company"]
    abbr = "".join(word[0] for word in company.split())[:5].upper()
    # Indian financial year: April to March.
    start = date.today().year if date.today().month >= 4 else date.today().year - 1
    result = setup_complete({
        "language": "English", "country": "India", "timezone": "Asia/Kolkata", "currency": "INR",
        "full_name": "Administrator", "email": "admin@example.com",
        "company_name": company, "company_abbr": abbr, "chart_of_accounts": "Standard",
        "fy_start_date": f"{start}-04-01", "fy_end_date": f"{start + 1}-03-31",
        "setup_demo": 0,
    })
    if (result or {}).get("status") == "fail":
        raise SystemExit("ERPNext could not complete the company setup.")
    frappe.db.commit()
    print(f"Company {company} created. Adding demo data…", flush=True)
    from erpnext.setup.demo import setup_demo_data

    setup_demo_data()
    frappe.db.commit()
    for doctype in ("Item", "Customer", "Supplier", "Warehouse", "Account", "Sales Order", "Purchase Order"):
        print(f"{doctype}: {frappe.db.count(doctype)}")
finally:
    frappe.destroy()
