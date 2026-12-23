"""Run inside the new bench: complete ERPNext's setup wizard and add demo data.

Must work with the old Python and ERPNext releases too.
"""

import json
import os
from datetime import date, timedelta

import frappe

values = json.loads(os.environ["BC_SEED"])
frappe.init(site=values["site"], sites_path=".")
frappe.connect()
frappe.set_user("Administrator")

COUNTED = ("Item", "Customer", "Supplier", "Warehouse", "Account", "Sales Order", "Purchase Order")


def leaf(doctype):
    return frappe.db.get_value(doctype, {"is_group": 0}, "name")


def add(data):
    return frappe.get_doc(data).insert(ignore_permissions=True)


def simple_demo_data(company):
    """For releases without ERPNext's own demo data."""
    items = [add({"doctype": "Item", "item_code": name, "item_name": name, "item_group": leaf("Item Group"),
                  "stock_uom": "Nos", "is_stock_item": 1}).name
             for name in ("Laptop", "Monitor", "Keyboard", "Mouse", "Printer", "Router", "Webcam", "Headset")]
    customers = [add({"doctype": "Customer", "customer_name": name, "customer_group": leaf("Customer Group"),
                      "territory": leaf("Territory")}).name
                 for name in ("Deccan Retail", "Konkan Foods", "Sahyadri Textiles")]
    suppliers = [add({"doctype": "Supplier", "supplier_name": name, "supplier_group": leaf("Supplier Group")}).name
                 for name in ("Pune Electronics", "Mumbai Components", "Nashik Supplies")]
    warehouse = frappe.db.get_value("Warehouse", {"company": company, "is_group": 0, "warehouse_name": "Stores"})
    later = str(date.today() + timedelta(days=7))
    lines = [{"item_code": item, "qty": 5, "rate": 1500, "warehouse": warehouse} for item in items[:3]]
    for customer in customers:
        add({"doctype": "Sales Order", "company": company, "customer": customer, "delivery_date": later,
             "items": [dict(line, delivery_date=later) for line in lines]}).submit()
    for supplier in suppliers:
        add({"doctype": "Purchase Order", "company": company, "supplier": supplier, "schedule_date": later,
             "items": [dict(line, schedule_date=later) for line in lines]}).submit()


try:
    from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

    company = values["company"]
    abbr = "".join(word[0] for word in company.split())[:5].upper()
    # Indian financial year: April to March.
    start = date.today().year if date.today().month >= 4 else date.today().year - 1
    # No email or name: the Administrator user already exists, and giving them makes
    # some releases try to create a second user.
    result = setup_complete({
        "language": "english", "country": "India", "timezone": "Asia/Kolkata", "currency": "INR",
        "company_name": company, "company_abbr": abbr, "company_tagline": company, "chart_of_accounts": "Standard",
        "fy_start_date": "%d-04-01" % start, "fy_end_date": "%d-03-31" % (start + 1),
        "domains": ["Distribution"], "domain": "Distribution", "setup_demo": 0,
    })
    if (result or {}).get("status") == "fail" or not frappe.db.exists("Company", company):
        raise SystemExit("ERPNext could not complete the company setup.")
    frappe.db.commit()
    print("Company %s created. Adding demo data..." % company, flush=True)
    try:
        from erpnext.setup.demo import setup_demo_data
    except ImportError:
        setup_demo_data = None
    # ERPNext 14 has the demo code but registers nothing for it to create.
    if setup_demo_data and frappe.get_hooks("demo_master_doctypes"):
        setup_demo_data()
    else:
        simple_demo_data(company)
    frappe.db.commit()
    for doctype in COUNTED:
        print("%s: %s" % (doctype, frappe.db.count(doctype)))
    if not frappe.db.count("Item"):
        raise SystemExit("No demo data was created.")
finally:
    frappe.destroy()
