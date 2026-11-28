#!/usr/bin/env python3
"""
Seed the ERP tables with realistic demo data.

Run from the backend directory so app imports resolve:
    cd /path/to/DistroIQ/backend
    .venv/bin/python ../scripts/seed_erp.py

Idempotent: if warehouses already exist, exits without inserting.
"""
import asyncio
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Make `app` importable when running from repo root or scripts/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from sqlalchemy import select, func, text  # noqa: E402

from app.core.database import AsyncSessionLocal  # noqa: E402
from app.models.erp import Customer, Order, Product, Supplier, Warehouse  # noqa: E402

random.seed(42)
NOW = datetime.now(timezone.utc)


# ── Warehouse definitions ──────────────────────────────────────────────────

WAREHOUSES = [
    dict(name="Birmingham Central",  location="Birmingham, B1 1BB",     capacity_units=5_000,  current_units=4_400),  # 88.0 %
    dict(name="Manchester North",    location="Manchester, M4 2AB",     capacity_units=8_000,  current_units=6_000),  # 75.0 %
    dict(name="Leeds East",          location="Leeds, LS9 7TF",          capacity_units=3_500,  current_units=2_100),  # 60.0 %
    dict(name="London Gateway",      location="Tilbury, RM18 7JY",       capacity_units=12_000, current_units=9_840),  # 82.0 %
    dict(name="Glasgow West",        location="Glasgow, G52 4TX",        capacity_units=4_000,  current_units=3_510),  # 87.75 %
]

# ── Supplier definitions ───────────────────────────────────────────────────

SUPPLIERS = [
    dict(name="Apex Lubricants Ltd",       contact_name="James Whitfield",  contact_email="james.whitfield@apexlubricants.co.uk",  phone="+44 121 456 7890", lead_days=14),
    dict(name="British Bearings Co",       contact_name="Sarah Chen",       contact_email="s.chen@britishbearings.com",             phone="+44 113 278 4500", lead_days=10),
    dict(name="Precision Hydraulics Ltd",  contact_name="Mike Torres",      contact_email="m.torres@precision-hyd.co.uk",           phone="+44 161 832 9100", lead_days=21),
    dict(name="Northern Electrical Supply",contact_name="Emma Davis",       contact_email="emma@northelec.co.uk",                   phone="+44 114 272 6600", lead_days=7),
    dict(name="Fastenings Direct",         contact_name="Rob Clarke",       contact_email="rclarke@fasteningsdirect.com",           phone="+44 1274 554 300", lead_days=5),
    dict(name="ProFilter Systems",         contact_name="Anna Wells",       contact_email="a.wells@profilter.co.uk",                phone="+44 1902 612 400", lead_days=12),
    dict(name="UK Seals & Gaskets",        contact_name="Tom Newman",       contact_email="tnewman@ukseals.co.uk",                  phone="+44 1384 410 200", lead_days=8),
    dict(name="HydroTech Parts Ltd",       contact_name="Lisa Park",        contact_email="l.park@hydrotech-parts.co.uk",           phone="+44 121 789 3300", lead_days=18),
]

# ── Product definitions ────────────────────────────────────────────────────
# (sku, name, category, unit_cost, stock_level, reorder_threshold, reorder_qty, bin_location, warehouse_idx, supplier_idx)

# Critical stock items (guaranteed to be below threshold)
CRITICAL_PRODUCTS = [
    ("MO-7742", "High-Grade Engine Oil 5W-40 20L",        "Lubricants",     24.99,   3,   50, 200, "A-14-C", 0, 0),
    ("BR-1005", "Deep Groove Ball Bearing 6205-2RS",       "Bearings",        3.85,   0,   10, 100, "B-03-A", 0, 1),
    ("HY-3007", "Hydraulic Cylinder Seal Kit 80mm",        "Hydraulics",     45.50,   4,   20,  40, "C-07-B", 1, 2),
    ("EL-2003", "24V DC Motor Controller 10A",             "Electrical",     89.99,   8,   15,  25, "D-02-F", 2, 3),
    ("FA-4002", "M16 Structural Bolts Grade 8.8 (50pk)",   "Fastenings",     12.40,   1,    8, 200, "E-01-A", 3, 4),
    ("FI-5004", "Hydraulic Return Filter 10 Micron",       "Filters",        28.75,  12,   25,  50, "F-04-C", 4, 5),
    ("SE-6008", "High-Temp Viton O-Ring Kit 100pc",        "Seals & Gaskets",18.30,   5,   12,  60, "G-08-D", 1, 6),
]

# Regular (healthy stock) products — 8 to 10 per category
REGULAR_PRODUCTS = [
    # Lubricants (Apex, warehouse 0 = Birmingham)
    ("MO-7001", "Gear Oil EP 80W-90 20L",              "Lubricants",      22.50, 145,  30, 100, "A-01-A", 0, 0),
    ("MO-7002", "Hydraulic Oil HV46 20L",              "Lubricants",      19.99,  88,  20,  80, "A-01-B", 0, 0),
    ("MO-7003", "Compressor Oil ISO 46 4L",            "Lubricants",      15.50, 220,  40, 150, "A-02-A", 0, 0),
    ("MO-7004", "Penetrating Oil 500ml Aerosol",       "Lubricants",       5.99, 340,  60, 300, "A-02-B", 0, 0),
    ("MO-7005", "Grease Multipurpose EP2 500g",        "Lubricants",       8.25, 190,  50, 200, "A-03-A", 0, 0),
    ("MO-7006", "Chain & Cable Oil 1L",                "Lubricants",      11.75,  75,  25, 100, "A-03-B", 0, 0),
    ("MO-7007", "Anti-Seize Compound 500g",            "Lubricants",      14.20,  95,  20,  80, "A-04-A", 0, 0),
    ("MO-7008", "Food Grade Oil H1 5L",                "Lubricants",      35.00,  62,  15,  50, "A-04-B", 0, 0),
    ("MO-7009", "Rust Inhibitor Concentrate 1L",       "Lubricants",      18.90, 110,  30, 120, "A-05-A", 0, 0),
    ("MO-7010", "Slideway Oil 68 4L",                  "Lubricants",      21.40,  77,  20,  80, "A-05-B", 0, 0),
    # Bearings (British Bearings, warehouse 0 = Birmingham)
    ("BR-1001", "Cylindrical Roller Bearing NU208",    "Bearings",        18.60, 120,  20,  80, "B-01-A", 0, 1),
    ("BR-1002", "Angular Contact Bearing 7205",        "Bearings",        22.30,  95,  15,  60, "B-01-B", 0, 1),
    ("BR-1003", "Taper Roller Bearing 32205",          "Bearings",        14.75, 180,  25, 100, "B-02-A", 0, 1),
    ("BR-1004", "Thrust Ball Bearing 51105",           "Bearings",         6.90, 240,  40, 150, "B-02-B", 0, 1),
    ("BR-1006", "Self-Aligning Ball Bearing 1206",     "Bearings",        11.20, 160,  25, 100, "B-03-B", 0, 1),
    ("BR-1007", "Needle Roller Bearing NK17/16",       "Bearings",         8.45, 200,  30, 120, "B-04-A", 0, 1),
    ("BR-1008", "Spherical Roller Bearing 22205",      "Bearings",        34.90,  85,  15,  50, "B-04-B", 0, 1),
    ("BR-1009", "Insert Bearing UC205",                "Bearings",        12.60, 140,  20,  80, "B-05-A", 0, 1),
    ("BR-1010", "Linear Ball Bearing LM12UU",          "Bearings",         4.25, 310,  50, 200, "B-05-B", 0, 1),
    # Hydraulics (Precision Hydraulics, warehouse 1 = Manchester)
    ("HY-3001", "Hydraulic Pump Gear 16cc/rev",        "Hydraulics",     185.00,  45,  10,  20, "C-01-A", 1, 2),
    ("HY-3002", "Hydraulic Directional Valve 4/2",     "Hydraulics",     220.50,  38,   8,  15, "C-01-B", 1, 2),
    ("HY-3003", "Hydraulic Filter Housing 3/4\"",      "Hydraulics",      65.30,  72,  12,  30, "C-02-A", 1, 2),
    ("HY-3004", "High-Pressure Hose 3/8\" 1.5m",       "Hydraulics",      28.90, 115,  20,  60, "C-02-B", 1, 2),
    ("HY-3005", "Hydraulic Accumulator 1L 250bar",     "Hydraulics",     340.00,  22,   5,  10, "C-03-A", 1, 2),
    ("HY-3006", "Pressure Relief Valve 100-350bar",    "Hydraulics",      92.75,  56,  10,  25, "C-03-B", 1, 2),
    ("HY-3008", "Hydraulic Manifold Block 4-station",  "Hydraulics",     158.40,  31,   8,  15, "C-04-A", 1, 2),
    ("HY-3009", "Flow Control Valve 3/8\" BSP",        "Hydraulics",      44.20,  90,  15,  40, "C-04-B", 1, 2),
    ("HY-3010", "Hydraulic Cylinder 100mm x 500mm",    "Hydraulics",     425.00,  18,   4,   8, "C-05-A", 1, 2),
    # Electrical (Northern Electrical, warehouse 2 = Leeds)
    ("EL-2001", "3-Phase Induction Motor 1.5kW",       "Electrical",     185.00,  24,   5,  10, "D-01-A", 2, 3),
    ("EL-2002", "Variable Speed Drive 2.2kW",          "Electrical",     320.00,  16,   4,   8, "D-01-B", 2, 3),
    ("EL-2004", "Contactor LC1D09 230V",               "Electrical",      28.90, 145,  20,  80, "D-02-G", 2, 3),
    ("EL-2005", "Thermal Overload Relay LR2D13",       "Electrical",      22.40, 180,  25, 100, "D-03-A", 2, 3),
    ("EL-2006", "MCB 16A Type C 10kA",                 "Electrical",       8.75, 320,  50, 200, "D-03-B", 2, 3),
    ("EL-2007", "Rotary Cam Switch 16A 4-position",    "Electrical",      42.60,  88,  15,  50, "D-04-A", 2, 3),
    ("EL-2008", "Push Button Station IP65 3-button",   "Electrical",      65.20,  55,  10,  30, "D-04-B", 2, 3),
    ("EL-2009", "E-Stop Mushroom Head 40mm",           "Electrical",      14.30, 210,  30, 120, "D-05-A", 2, 3),
    ("EL-2010", "Panel Indicator Light 22mm Green",    "Electrical",       3.90, 440,  60, 250, "D-05-B", 2, 3),
    # Fastenings (Fastenings Direct, warehouse 3 = London)
    ("FA-4001", "M12 Hex Bolts Grade 10.9 (100pk)",    "Fastenings",      8.60, 480,  80, 400, "E-01-B", 3, 4),
    ("FA-4003", "M8 Nyloc Nuts A2 SS (100pk)",         "Fastenings",      5.40, 620, 100, 500, "E-02-A", 3, 4),
    ("FA-4004", "M10 Spring Washers BZP (100pk)",      "Fastenings",      3.20, 750, 120, 600, "E-02-B", 3, 4),
    ("FA-4005", "A2 SS Allen Key Bolts M6 (50pk)",     "Fastenings",      7.80, 380,  60, 300, "E-03-A", 3, 4),
    ("FA-4006", "Chemical Anchor Capsule M16",         "Fastenings",     12.90, 195,  30, 120, "E-03-B", 3, 4),
    ("FA-4007", "Hex Flange Nut M12 (50pk)",           "Fastenings",      6.10, 415,  70, 280, "E-04-A", 3, 4),
    ("FA-4008", "Self-Tapping Screw 4.2x19 (100pk)",   "Fastenings",      4.20, 560,  90, 400, "E-04-B", 3, 4),
    ("FA-4009", "Rivet Nut M8 Flanged (50pk)",         "Fastenings",      9.30, 290,  50, 200, "E-05-A", 3, 4),
    ("FA-4010", "Threaded Rod M12 x 1m",               "Fastenings",     11.50, 165,  25, 100, "E-05-B", 3, 4),
    # Filters (ProFilter, warehouse 4 = Glasgow)
    ("FI-5001", "Oil Filter Spin-On HF6553",           "Filters",         8.90, 285,  40, 160, "F-01-A", 4, 5),
    ("FI-5002", "Air Filter Element PA2765",           "Filters",        14.60, 175,  25, 100, "F-01-B", 4, 5),
    ("FI-5003", "Fuel Filter In-line 8mm",             "Filters",         6.40, 340,  50, 200, "F-02-A", 4, 5),
    ("FI-5005", "Strainer Filter 1\" BSP 60 Mesh",     "Filters",        18.20, 165,  25,  80, "F-03-A", 4, 5),
    ("FI-5006", "Compressed Air Coalescing Filter 3/8\"","Filters",       42.80,  96,  15,  40, "F-03-B", 4, 5),
    ("FI-5007", "Water Separator Bowl 3/8\"",          "Filters",        28.50, 118,  20,  60, "F-04-A", 4, 5),
    ("FI-5008", "Dust Collector Bag (5-pack)",         "Filters",        22.40, 145,  25, 100, "F-04-D", 4, 5),
    ("FI-5009", "Cartridge Filter 1 Micron 10\"",      "Filters",        12.90, 220,  35, 140, "F-05-A", 4, 5),
    ("FI-5010", "Y-Strainer 1\" BSP SS",               "Filters",        34.70,  80,  15,  40, "F-05-B", 4, 5),
    # Seals & Gaskets (UK Seals, warehouse 1 = Manchester)
    ("SE-6001", "Nitrile O-Ring Kit 419pc",            "Seals & Gaskets", 28.90, 125,  20,  60, "G-01-A", 1, 6),
    ("SE-6002", "PTFE Tape 12mm x 12m (10pk)",         "Seals & Gaskets",  5.60, 480,  80, 320, "G-01-B", 1, 6),
    ("SE-6003", "Hydraulic Piston Seal 50mm",          "Seals & Gaskets", 14.20, 165,  25, 100, "G-02-A", 1, 6),
    ("SE-6004", "Shaft Seal 25x40x7mm",                "Seals & Gaskets",  3.90, 290,  45, 180, "G-02-B", 1, 6),
    ("SE-6005", "Flat Gasket Sheet 500x500mm 3mm",     "Seals & Gaskets", 18.40, 110,  18,  60, "G-03-A", 1, 6),
    ("SE-6006", "Spiral Wound Gasket DN50 PN16",       "Seals & Gaskets", 24.60,  96,  15,  50, "G-03-B", 1, 6),
    ("SE-6007", "Rod Seal 40x52x10mm PU",              "Seals & Gaskets", 11.80, 155,  25,  80, "G-04-A", 1, 6),
    ("SE-6009", "EPDM Square Section Cord 3mm/m",      "Seals & Gaskets",  4.10, 380,  60, 240, "G-05-A", 1, 6),
    ("SE-6010", "Flange Gasket DN40 PN10",             "Seals & Gaskets",  8.70, 215,  35, 140, "G-05-B", 1, 6),
    # Pneumatics (HydroTech, warehouse 2 = Leeds)
    ("PN-8001", "Pneumatic Cylinder 32x100mm DSN",     "Pneumatics",      48.90,  65,  10,  30, "H-01-A", 2, 7),
    ("PN-8002", "Solenoid Valve 5/2 G1/4\"",           "Pneumatics",      72.40,  45,   8,  20, "H-01-B", 2, 7),
    ("PN-8003", "FRL Unit G3/8\" Combination",         "Pneumatics",      85.20,  38,   6,  15, "H-02-A", 2, 7),
    ("PN-8004", "Pneumatic Fitting Push-in 8mm (10pk)","Pneumatics",      14.60, 210,  35, 140, "H-02-B", 2, 7),
    ("PN-8005", "Air Regulator 3/8\" 0-10bar",         "Pneumatics",      38.70,  72,  12,  40, "H-03-A", 2, 7),
    ("PN-8006", "Pneumatic Silencer G1/4\" (5pk)",     "Pneumatics",      12.30, 155,  25, 100, "H-03-B", 2, 7),
    ("PN-8007", "Proximity Sensor PNP M12 2m Cable",   "Pneumatics",      34.90,  88,  15,  50, "H-04-A", 2, 7),
    ("PN-8008", "Vacuum Ejector ZH07",                 "Pneumatics",      95.60,  28,   5,  15, "H-04-B", 2, 7),
    ("PN-8009", "Air Flow Meter Digital 10-200 l/min", "Pneumatics",     142.00,  19,   4,  10, "H-05-A", 2, 7),
    ("PN-8010", "Poly Tube 6mm OD x 4mm ID 25m",      "Pneumatics",      18.90, 140,  20,  80, "H-05-B", 2, 7),
]

# ── Customer definitions ────────────────────────────────────────────────────

CUSTOMERS = [
    # Platinum tier (3)
    dict(name="TechFlow Industries Ltd",     email="procurement@techflow.co.uk",     account_tier="Platinum", annual_spend=485_000, assigned_rep="Claire Morrison"),
    dict(name="Northern Rail Services",      email="purchasing@northernrail.co.uk",  account_tier="Platinum", annual_spend=610_000, assigned_rep="David Patel"),
    dict(name="Premier Automotive Group",    email="orders@premierautomotive.co.uk", account_tier="Platinum", annual_spend=392_000, assigned_rep="Claire Morrison"),
    # Gold tier (10)
    dict(name="Midlands Manufacturing Co",   email="buying@midlandsmfg.co.uk",       account_tier="Gold",     annual_spend=185_000, assigned_rep="James Reid"),
    dict(name="Coastal Shipping Ltd",        email="ops@coastalshipping.co.uk",      account_tier="Gold",     annual_spend=142_000, assigned_rep="David Patel"),
    dict(name="Apex Engineering Services",   email="procurement@apexeng.co.uk",      account_tier="Gold",     annual_spend=228_000, assigned_rep="Claire Morrison"),
    dict(name="Scottish Power Utilities",    email="supply@scotpow.co.uk",           account_tier="Gold",     annual_spend=165_000, assigned_rep="James Reid"),
    dict(name="Leeds Fabrication Works",     email="orders@leedsfab.co.uk",          account_tier="Gold",     annual_spend=118_000, assigned_rep="James Reid"),
    dict(name="BioProcess Solutions Ltd",    email="purchasing@bioprocess.co.uk",    account_tier="Gold",     annual_spend=203_000, assigned_rep="David Patel"),
    dict(name="Quarry Systems UK",           email="parts@quarrysystems.co.uk",      account_tier="Gold",     annual_spend=94_000,  assigned_rep="James Reid"),
    dict(name="Southern Logistics Group",    email="depot@southernlogistics.co.uk",  account_tier="Gold",     annual_spend=156_000, assigned_rep="Claire Morrison"),
    dict(name="Pipeline & Valve Services",   email="procurement@pvs-uk.co.uk",       account_tier="Gold",     annual_spend=132_000, assigned_rep="David Patel"),
    dict(name="Tyne & Wear Engineering",     email="orders@tyneweareng.co.uk",       account_tier="Gold",     annual_spend=89_000,  assigned_rep="James Reid"),
    # Silver tier active (12)
    dict(name="Greenfield Farm Supplies",    email="parts@greenfieldfarm.co.uk",     account_tier="Silver",   annual_spend=42_000,  assigned_rep="Sarah Hughes"),
    dict(name="Bristol Metal Pressings",     email="buying@bristolmetal.co.uk",      account_tier="Silver",   annual_spend=58_000,  assigned_rep="Sarah Hughes"),
    dict(name="Wolverhampton Plastics Ltd",  email="ops@wolvplastics.co.uk",         account_tier="Silver",   annual_spend=35_000,  assigned_rep="Sarah Hughes"),
    dict(name="East Anglian Pumps Ltd",      email="spares@eapumps.co.uk",           account_tier="Silver",   annual_spend=67_000,  assigned_rep="Sarah Hughes"),
    dict(name="Humberside Crane Hire",       email="workshop@humberside-crane.co.uk",account_tier="Silver",   annual_spend=28_000,  assigned_rep="Sarah Hughes"),
    dict(name="Vale of York Timber",         email="maintenance@voytimber.co.uk",    account_tier="Silver",   annual_spend=21_000,  assigned_rep="Sarah Hughes"),
    dict(name="Solent Marine Engineering",   email="parts@solentmarine.co.uk",       account_tier="Silver",   annual_spend=73_000,  assigned_rep="David Patel"),
    dict(name="Peak District Quarries",      email="plant@peakquarry.co.uk",         account_tier="Silver",   annual_spend=45_000,  assigned_rep="Sarah Hughes"),
    dict(name="Cumbria Renewable Energy",    email="maintenance@cumbriarenew.co.uk", account_tier="Silver",   annual_spend=38_000,  assigned_rep="James Reid"),
    dict(name="Aberdeen Offshore Support",   email="workshop@aberdeenoffshore.co.uk",account_tier="Silver",   annual_spend=82_000,  assigned_rep="David Patel"),
    dict(name="Thames Valley Packaging",     email="engineering@tvpackaging.co.uk",  account_tier="Silver",   annual_spend=29_000,  assigned_rep="Sarah Hughes"),
    dict(name="Cornwall Fishing Industries", email="maintenance@cornwallfish.co.uk", account_tier="Silver",   annual_spend=18_000,  assigned_rep="Sarah Hughes"),
    # Silver tier INACTIVE — no orders in last 60+ days (5 records)
    dict(name="Deeside Steel Holdings",      email="procurement@deedesesteel.co.uk", account_tier="Silver",   annual_spend=31_000,  assigned_rep="Sarah Hughes"),
    dict(name="Merseyside Tank Services",    email="admin@merseysidetank.co.uk",     account_tier="Silver",   annual_spend=25_000,  assigned_rep="Sarah Hughes"),
    dict(name="Norfolk Agricultural Ltd",    email="parts@norfolkagri.co.uk",        account_tier="Silver",   annual_spend=17_000,  assigned_rep="Sarah Hughes"),
    dict(name="Severn Estuary Dredging",     email="equipment@severndredge.co.uk",   account_tier="Silver",   annual_spend=44_000,  assigned_rep="David Patel"),
    dict(name="Shetland Island Services",    email="ops@shetlandisland.co.uk",       account_tier="Silver",   annual_spend=12_000,  assigned_rep="James Reid"),
]

# Indices of INACTIVE customers (last 5 in the list above — no recent orders)
INACTIVE_CUSTOMER_INDICES = {25, 26, 27, 28, 29}


def _days_ago(n: int) -> datetime:
    return NOW - timedelta(days=n)


def _hours_from_now(h: float) -> datetime:
    return NOW + timedelta(hours=h)


async def seed(db):
    # ── Idempotency check ──────────────────────────────────────────────────
    count = await db.scalar(select(func.count()).select_from(Warehouse))
    if count > 0:
        print(f"Already seeded ({count} warehouses found). Skipping.")
        return False

    print("Seeding ERP tables...")

    # ── Warehouses ─────────────────────────────────────────────────────────
    warehouses = [Warehouse(**w) for w in WAREHOUSES]
    db.add_all(warehouses)
    await db.flush()
    print(f"  Inserted {len(warehouses)} warehouses")

    # ── Suppliers ──────────────────────────────────────────────────────────
    suppliers = [Supplier(**s) for s in SUPPLIERS]
    db.add_all(suppliers)
    await db.flush()
    print(f"  Inserted {len(suppliers)} suppliers")

    # ── Products ───────────────────────────────────────────────────────────
    all_product_data = CRITICAL_PRODUCTS + REGULAR_PRODUCTS
    products = []
    for row in all_product_data:
        sku, name, cat, cost, stock, threshold, reorder_qty, bin_loc, w_idx, s_idx = row
        products.append(Product(
            sku=sku,
            name=name,
            category=cat,
            unit_cost=cost,
            stock_level=stock,
            reorder_threshold=threshold,
            reorder_quantity=reorder_qty,
            bin_location=bin_loc,
            warehouse_id=warehouses[w_idx].id,
            supplier_id=suppliers[s_idx].id,
        ))
    db.add_all(products)
    await db.flush()
    critical_count = sum(1 for p in products if p.stock_level <= p.reorder_threshold)
    print(f"  Inserted {len(products)} products ({critical_count} below reorder threshold)")

    # ── Customers ──────────────────────────────────────────────────────────
    customers = [Customer(**c) for c in CUSTOMERS]
    db.add_all(customers)
    await db.flush()
    print(f"  Inserted {len(customers)} customers ({len(INACTIVE_CUSTOMER_INDICES)} marked inactive)")

    # ── Orders ─────────────────────────────────────────────────────────────
    orders = []
    order_num = 20_800

    statuses = ["Open", "Open", "Picked", "Shipped", "Delivered"]  # weighted toward recent

    # Active customers (indices 0-24): 6-10 orders in last 60 days
    active_products = products[:40]  # use first 40 products for active orders
    for i, customer in enumerate(customers):
        if i in INACTIVE_CUSTOMER_INDICES:
            continue
        n_orders = random.randint(5, 10)
        for _ in range(n_orders):
            days_back = random.randint(0, 59)
            order_date = _days_ago(days_back)
            status = random.choice(statuses)
            product = random.choice(active_products)
            ship_days = random.randint(1, 7)
            ship_date = order_date + timedelta(days=ship_days)
            orders.append(Order(
                order_number=f"ORD-{order_num}",
                customer_id=customer.id,
                product_id=product.id,
                quantity=random.randint(1, 50),
                unit_price=float(product.unit_cost) * random.uniform(1.05, 1.35),
                status=status,
                order_date=order_date,
                ship_date=ship_date,
            ))
            order_num += 1

    # Inject a handful of Open orders shipping in the next 48h
    for h in [8, 18, 30, 42]:
        product = random.choice(active_products[:10])
        customer = customers[random.randint(0, 12)]
        orders.append(Order(
            order_number=f"ORD-{order_num}",
            customer_id=customer.id,
            product_id=product.id,
            quantity=random.randint(2, 20),
            unit_price=float(product.unit_cost) * 1.20,
            status="Open",
            order_date=_days_ago(3),
            ship_date=_hours_from_now(h),
        ))
        order_num += 1

    # Inactive customers: 1-2 old orders (>61 days ago), no recent ones
    old_products = products[40:60]
    for i in INACTIVE_CUSTOMER_INDICES:
        n_old = random.randint(1, 2)
        for _ in range(n_old):
            days_back = random.randint(62, 180)
            order_date = _days_ago(days_back)
            product = random.choice(old_products)
            orders.append(Order(
                order_number=f"ORD-{order_num}",
                customer_id=customers[i].id,
                product_id=product.id,
                quantity=random.randint(1, 20),
                unit_price=float(product.unit_cost) * 1.15,
                status="Delivered",
                order_date=order_date,
                ship_date=order_date + timedelta(days=5),
            ))
            order_num += 1

    db.add_all(orders)
    await db.flush()
    print(f"  Inserted {len(orders)} orders")

    await db.commit()
    return True


async def main():
    async with AsyncSessionLocal() as db:
        seeded = await seed(db)

    if seeded:
        print("\nSeed complete. Summary:")
        print("  Warehouses over 85%: Birmingham Central (88.0%), Glasgow West (87.75%)")
        print("  Critical SKUs: MO-7742 (3 units), BR-1005 (0 units), HY-3007 (4 units),")
        print("                 EL-2003 (8 units), FA-4002 (1 unit), FI-5004 (12 units), SE-6008 (5 units)")
        print("  Inactive customers: Deeside Steel, Merseyside Tank, Norfolk Agricultural,")
        print("                      Severn Estuary Dredging, Shetland Island Services")
    else:
        print("Nothing changed.")


if __name__ == "__main__":
    asyncio.run(main())
