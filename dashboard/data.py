"""Data layer: reads PharmaDW (SQL Server) when PHARMA_DW_CONN is set, otherwise returns demo data.
Both paths produce the same row dicts, then the same _shape_* functions build the JSON."""
import csv
import datetime as dt
import random
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from django.conf import settings
from . import queries as Q

CONN = settings.PHARMA_DW_CONN
CSV_DIR = Path(settings.PHARMA_DATA_DIR)
CSV_LIVE = (CSV_DIR / "FactSales.csv").exists()
LIVE = bool(CONN)

def _csv_number(value):
    """Parse the exported French-style decimal values, such as 12,270."""
    if value is None or value == "":
        return 0.0
    return float(str(value).strip().replace(" ", "").replace(",", "."))

@lru_cache(maxsize=None)
def _csv_rows(filename):
    path = CSV_DIR / filename
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            with path.open("r", encoding=encoding, newline="") as fh:
                return tuple(csv.DictReader(fh))
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Unable to decode {path}")

@lru_cache(maxsize=1)
def _csv_tables():
    products = {r["ProductKey"]: r for r in _csv_rows("DimProduct.csv")}
    customers = {r["CustomerKey"]: r for r in _csv_rows("DimCustomer.csv")}
    suppliers = {r["SupplierKey"]: r for r in _csv_rows("DimSupplier.csv")}
    dates = {r["DateKey"]: r for r in _csv_rows("DimDate.csv")}
    doc_types = {r["DocTypeKey"]: r for r in _csv_rows("DocType.csv")}
    sales = []
    for row in _csv_rows("FactSales.csv"):
        date = dates.get(row["DateKey"], {})
        sales.append({**row, "date": date.get("FullDate", ""), "year_month": date.get("YearMonth", ""),
                      "month_label": f"{date.get('MonthName', '')[:3]} {date.get('Year', '')[-2:]}",
                      "product": products.get(row["ProductKey"], {}), "customer": customers.get(row["CustomerKey"], {}),
                      "doc": doc_types.get(row["DocTypeKey"], {})})
    purchases = []
    for row in _csv_rows("FactPurchases.csv"):
        purchases.append({**row, "product": products.get(row["ProductKey"], {}),
                          "supplier": suppliers.get(row["SupplierKey"], {}), "doc": doc_types.get(row["DocTypeKey"], {})})
    return {"products": products, "customers": customers, "suppliers": suppliers, "dates": dates,
            "sales": sales, "purchases": purchases, "movements": list(_csv_rows("FactMouv.csv"))}
MODE = "Live · PharmaDW" if LIVE else "Demo data"

def _rows(sql, params=()):
    import pyodbc
    with pyodbc.connect(CONN, timeout=10) as cn:
        cur = cn.cursor()
        cur.execute(sql, params)
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]

def _f(v):
    return float(v or 0)

def _month_list(months, anchor=None):
    anchor = (anchor or dt.date.today()).replace(day=1)
    out = []
    for i in range(months - 1, -1, -1):
        y, m = anchor.year, anchor.month - i
        while m <= 0:
            m += 12
            y -= 1
        out.append((y, m))
    return out

# ---------------------------------------------------------------- shapes
def _shape_sales(monthly, top, bycat):
    s = [_f(r["sales"]) for r in monthly]
    q = [_f(r["qty"]) for r in monthly]
    mg = [_f(r["margin"]) for r in monthly]
    total = sum(s)
    growth = (s[-1] - s[-2]) / s[-2] * 100 if len(s) > 1 and s[-2] else 0
    return {
        "kpis": {"total": total, "qty": sum(q), "margin": sum(mg) / total * 100 if total else 0, "growth": growth},
        "trend": {"labels": [r["label"] for r in monthly], "sales": s, "qty": q},
        "top": {"labels": [r["name"] for r in top], "values": [_f(r["sales"]) for r in top]},
        "bycat": {"labels": [r["category"] for r in bycat], "values": [_f(r["sales"]) for r in bycat]},
    }

def _shape_stock(rows):
    items = []
    for r in rows:
        stock, daily = _f(r["stock"]), _f(r["daily"])
        days = stock / daily if daily else 99
        risk = "High" if days < 7 else "Medium" if days < 15 else "Low"  # replace with your ML risk column if you have one
        items.append({"name": r["name"], "supplier": r["supplier"], "stock": stock, "reorder": _f(r["reorder"]),
                      "days": round(min(days, 99), 1), "risk": risk, "value": _f(r["value"])})
    sup = defaultdict(float)
    for i in items:
        sup[i["supplier"]] += i["value"]
    sup = sorted(sup.items(), key=lambda kv: -kv[1])[:6]
    counts = {k: sum(1 for i in items if i["risk"] == k) for k in ("High", "Medium", "Low")}
    return {
        "kpis": {"at_risk": counts["High"], "avg_days": round(sum(i["days"] for i in items) / len(items), 1) if items else 0,
                 "value": sum(i["value"] for i in items)},
        "reorder": sorted(items, key=lambda i: i["days"])[:12],
        "risk": {"labels": list(counts), "values": list(counts.values())},
        "suppliers": {"labels": [k for k, _ in sup], "values": [v for _, v in sup]},
    }

def _shape_customers(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r["segment"]].append(r)
    segs = []
    for name, g in groups.items():
        segs.append({"name": name, "count": len(g), "spend": sum(_f(x["monetary"]) for x in g) / len(g),
                     "freq": sum(_f(x["frequency"]) for x in g) / len(g), "recency": sum(_f(x["recency"]) for x in g) / len(g),
                     "total": sum(_f(x["monetary"]) for x in g)})
    segs.sort(key=lambda s: -s["spend"])
    notes = ["Best customers: buy often and spend the most", "Regular customers: steady, mid-level spending",
             "Occasional customers: rare purchases, at risk of leaving"]
    for i, s in enumerate(segs):
        s["note"] = notes[min(i, len(notes) - 1)] if len(segs) == 3 else f"Average {s['freq']:.1f} purchases"
    step = max(1, len(rows) // 250)
    pts = {n: [{"x": _f(r["frequency"]), "y": _f(r["monetary"])} for r in g[::step]] for n, g in groups.items()}
    n_freq = sum(_f(r["frequency"]) for r in rows)
    return {
        "kpis": {"customers": len(rows), "basket": sum(_f(r["monetary"]) for r in rows) / n_freq if n_freq else 0,
                 "repeat": sum(1 for r in rows if _f(r["frequency"]) > 1) / len(rows) * 100 if rows else 0,
                 "top": max(segs, key=lambda s: s["total"])["name"] if segs else "-"},
        "segments": segs, "points": pts,
    }

def _shape_anomalies(rows):
    cases = sorted(({"type": r["type"], "customer": r["customer"], "product": r["product"] or "-",
                     "detail": r["detail"], "score": round(_f(r["score"]), 2)} for r in rows), key=lambda c: -c["score"])[:60]
    by = defaultdict(int)
    for c in cases:
        by[c["type"]] += 1
    stopped = sum(1 for c in cases if c["type"].lower().startswith("stop"))
    return {"kpis": {"flagged": len(cases), "stopped": stopped, "large": len(cases) - stopped},
            "cases": cases, "by_type": {"labels": list(by), "values": list(by.values())}}

# ---------------------------------------------------------------- live
def _since(months):
    mx = _rows(Q.MAX_DATE)[0]["mx"]
    y, m = mx.year, mx.month - (months - 1)
    while m <= 0:
        m += 12
        y -= 1
    return dt.date(y, m, 1)

def _live(name, months, category):
    if name == "sales":
        since, cat = _since(months), (" AND p.Category = ?" if category else "")
        p = [since] + ([category] if category else [])
        return _shape_sales(_rows(Q.SALES_MONTHLY.format(cat=cat), p), _rows(Q.TOP_PRODUCTS.format(cat=cat), p),
                            _rows(Q.BY_CATEGORY, [since]))
    if name == "stock":
        return _shape_stock(_rows(Q.STOCK))
    if name == "customers":
        return _shape_customers(_rows(Q.SEGMENTS))
    return _shape_anomalies(_rows(Q.ANOMALIES))

# ---------------------------------------------------------------- demo
PRODUCTS = [  # name, category, supplier, units/month, price (TND), margin rate
    ("Paracetamol 500 mg", "Pain relief", "MedSupply Tunis", 900, 2.4, .32), ("Ibuprofen 400 mg", "Pain relief", "MedSupply Tunis", 520, 3.9, .30),
    ("Amoxicillin 1 g", "Antibiotics", "Carthage Pharma", 310, 11.5, .24), ("Azithromycin 500 mg", "Antibiotics", "Carthage Pharma", 140, 18.0, .22),
    ("Vitamin C 1000", "Vitamins", "BioNord", 380, 9.8, .41), ("Magnesium B6", "Vitamins", "BioNord", 260, 14.2, .43),
    ("Omeprazole 20 mg", "Digestive", "Pharma Plus", 330, 6.5, .28), ("Cough syrup", "Cold & flu", "Pharma Plus", 410, 7.9, .35),
    ("Nasal spray", "Cold & flu", "Sahara Distribution", 360, 8.4, .37), ("Hand sanitizer", "Hygiene", "Sahara Distribution", 450, 3.2, .45),
    ("Baby formula 2", "Baby care", "Pharma Plus", 190, 32.0, .18), ("Sunscreen SPF50", "Skin care", "BioNord", 170, 27.5, .40),
]
SEASON = {"Cold & flu": lambda m: 1.45 if m in (11, 12, 1, 2) else .75, "Skin care": lambda m: 1.5 if m in (5, 6, 7, 8) else .7}

def _units(p, y, m, idx):
    rng = random.Random(f"{p[0]}-{y}-{m}")
    return round(p[3] * SEASON.get(p[1], lambda _: 1)(m) * rng.uniform(.86, 1.14) * (1 + .012 * idx))

def _demo_sales(months, category):
    ml = _month_list(months)
    monthly = []
    for idx, (y, m) in enumerate(ml):
        sales = qty = margin = 0
        for p in PRODUCTS:
            if category and p[1] != category:
                continue
            u = _units(p, y, m, idx)
            sales += u * p[4]; qty += u; margin += u * p[4] * p[5]
        monthly.append({"label": dt.date(y, m, 1).strftime("%b %y"), "sales": sales, "qty": qty, "margin": margin})
    per, bycat = defaultdict(float), defaultdict(float)
    for idx, (y, m) in enumerate(ml):
        for p in PRODUCTS:
            v = _units(p, y, m, idx) * p[4]
            bycat[p[1]] += v
            if not category or p[1] == category:
                per[p[0]] += v
    top = [{"name": k, "sales": v} for k, v in sorted(per.items(), key=lambda kv: -kv[1])[:7]]
    return _shape_sales(monthly, top, [{"category": k, "sales": v} for k, v in sorted(bycat.items(), key=lambda kv: -kv[1])])

def _demo_stock():
    rng = random.Random(7)
    rows = []
    for p in PRODUCTS:
        daily = p[3] / 30 * rng.uniform(.8, 1.2)
        stock = daily * rng.choice([3, 5, 9, 12, 18, 26, 34, 41])
        rows.append({"name": p[0], "supplier": p[2], "stock": round(stock), "reorder": round(daily * 14), "daily": daily,
                     "value": stock * p[4] * .7})
    return _shape_stock(rows)

def _demo_customers():
    rng = random.Random(11)
    spec = [("Loyal", .2, (12, 30), (900, 3000), (1, 20)), ("Regular", .45, (4, 11), (250, 900), (10, 60)),
            ("Occasional", .35, (1, 3), (20, 250), (40, 300))]
    rows = []
    for i in range(240):
        r = rng.random(); acc = 0
        for name, w, f, mo, re in spec:
            acc += w
            if r <= acc:
                rows.append({"customer": f"C-{1000 + i}", "segment": name, "frequency": rng.randint(*f),
                             "monetary": rng.uniform(*mo), "recency": rng.randint(*re)})
                break
    return _shape_customers(rows)

def _demo_anomalies():
    rng = random.Random(5)
    rows = []
    for i in range(18):
        p = rng.choice(PRODUCTS)[0]; c = f"C-{rng.randint(1000, 1239)}"
        if i % 3:
            k, j = rng.randint(5, 11), rng.randint(3, 6)
            rows.append({"type": "Stopped buying", "customer": c, "product": p,
                         "detail": f"Bought every month for {k} months, nothing in the last {j} months", "score": rng.uniform(.6, .98)})
        else:
            usual = rng.randint(2, 8)
            rows.append({"type": "Unusually large quantity", "customer": c, "product": p,
                         "detail": f"Bought {usual * rng.randint(9, 20)} units in one purchase (usual: {usual})", "score": rng.uniform(.65, .99)})
    return _shape_anomalies(rows)

def _csv_date(value):
    return dt.date.fromisoformat(value)

def _csv_sales_data(months, category):
    t = _csv_tables(); rows = [r for r in t["sales"] if not r["doc"].get("IsRefund", "False") == "True"]
    max_date = max((_csv_date(r["date"]) for r in rows), default=dt.date.today())
    first_month = (max_date.replace(day=1).year, max_date.replace(day=1).month - months + 1)
    while first_month[1] <= 0:
        first_month = (first_month[0] - 1, first_month[1] + 12)
    since = dt.date(first_month[0], first_month[1], 1)
    rows = [r for r in rows if _csv_date(r["date"]) >= since and (not category or r["product"].get("Family") == category)]
    costs = defaultdict(float); cost_qty = defaultdict(float)
    for r in t["purchases"]:
        q = _csv_number(r["Quantity"])
        if q and r["doc"].get("IsRefund") != "True":
            costs[r["ProductKey"]] += _csv_number(r["TotalHT"]); cost_qty[r["ProductKey"]] += q
    monthly = defaultdict(lambda: {"sales": 0.0, "qty": 0.0, "margin": 0.0, "label": ""})
    products = defaultdict(float); categories = defaultdict(float)
    for r in rows:
        amount = _csv_number(r["TotalHT"]); qty = _csv_number(r["Quantity"]); key = r["year_month"]
        monthly[key]["label"] = r["month_label"]; monthly[key]["sales"] += amount; monthly[key]["qty"] += qty
        margin = amount - qty * (costs[r["ProductKey"]] / cost_qty[r["ProductKey"]] if cost_qty[r["ProductKey"]] else 0)
        monthly[key]["margin"] += margin; products[r["product"].get("ProductName", "Unknown")] += amount
        categories[r["product"].get("Family", "Unknown")] += amount
    ordered = [monthly[k] for k in sorted(monthly)]
    return _shape_sales(ordered, [{"name": k, "sales": v} for k, v in sorted(products.items(), key=lambda x: -x[1])[:7]],
                        [{"category": k, "sales": v} for k, v in sorted(categories.items(), key=lambda x: -x[1])])

def _csv_stock_data():
    t = _csv_tables(); latest = {}
    for r in t["movements"]:
        key = r["ProductKey"]
        marker = (r.get("MovementDateTime", ""), int(r.get("MovementKey", 0)))
        if key not in latest or marker > latest[key][0]:
            latest[key] = (marker, r)
    costs = defaultdict(float); quantities = defaultdict(float); suppliers = {}
    for r in t["purchases"]:
        q = _csv_number(r["Quantity"])
        if q and r["doc"].get("IsRefund") != "True":
            costs[r["ProductKey"]] += _csv_number(r["TotalHT"]); quantities[r["ProductKey"]] += q
            suppliers[r["ProductKey"]] = r["supplier"].get("SupplierName", "Unknown")
    sale_days = max((_csv_date(r["date"]) for r in t["sales"]), default=dt.date.today()) - min((_csv_date(r["date"]) for r in t["sales"]), default=dt.date.today())
    days = max(1, sale_days.days + 1); daily = defaultdict(float)
    for r in t["sales"]:
        if r["doc"].get("IsRefund") != "True": daily[r["ProductKey"]] += max(0, _csv_number(r["Quantity"])) / days
    rows = []
    for key, (_, movement) in latest.items():
        p = t["products"].get(key, {}); stock = max(0, _csv_number(movement.get("BalanceAfter")))
        cost = costs[key] / quantities[key] if quantities[key] else 0; rows.append({"name": p.get("ProductName", "Unknown"),
            "supplier": suppliers.get(key, "Unknown"), "stock": stock, "reorder": daily[key] * 14, "daily": daily[key], "value": stock * cost})
    return _shape_stock(rows)

def _csv_customer_data():
    t = _csv_tables(); rows = [r for r in t["sales"] if r["customer"].get("CustomerKey", r["CustomerKey"]) != "-1" and r["doc"].get("IsRefund") != "True"]
    max_date = max((_csv_date(r["date"]) for r in rows), default=dt.date.today()); grouped = defaultdict(list)
    for r in rows: grouped[r["CustomerKey"]].append(r)
    stats = []
    for key, values in grouped.items():
        spend = sum(_csv_number(r["TotalHT"]) for r in values); freq = len({r["DocumentId"] for r in values})
        recency = (max_date - max(_csv_date(r["date"]) for r in values)).days
        stats.append({"customer": values[0]["customer"].get("CustomerName", key), "segment": "", "frequency": freq, "monetary": spend, "recency": recency})
    median_spend = sorted((r["monetary"] for r in stats))[len(stats) // 2] if stats else 0
    median_freq = sorted((r["frequency"] for r in stats))[len(stats) // 2] if stats else 0
    for r in stats:
        r["segment"] = "Loyal" if r["monetary"] >= median_spend and r["frequency"] >= median_freq else "Regular" if r["monetary"] >= median_spend or r["frequency"] >= median_freq else "Occasional"
    return _shape_customers(stats)

def _csv_anomaly_data():
    t = _csv_tables(); by_product = defaultdict(list)
    for r in t["sales"]:
        if r["doc"].get("IsRefund") != "True": by_product[r["ProductKey"]].append(_csv_number(r["Quantity"]))
    cases = []
    for r in t["sales"]:
        q = _csv_number(r["Quantity"]); values = by_product[r["ProductKey"]]
        avg = sum(values) / len(values) if values else 0
        if q > max(10, avg * 4):
            cases.append({"type": "Unusually large quantity", "customer": r["customer"].get("CustomerName", "Unknown"),
                          "product": r["product"].get("ProductName", "Unknown"), "detail": f"Sold {q:.0f} units (average: {avg:.1f})", "score": min(0.99, q / max(q, avg * 10))})
    return _shape_anomalies(cases)

def _csv_get(name, months, category):
    if name == "sales": return _csv_sales_data(months, category)
    if name == "stock": return _csv_stock_data()
    if name == "customers": return _csv_customer_data()
    return _csv_anomaly_data()

def get(name, months, category):
    if LIVE:
        return _live(name, months, category)
    return {"sales": lambda: _demo_sales(months, category), "stock": _demo_stock,
            "customers": _demo_customers, "anomalies": _demo_anomalies}[name]()
