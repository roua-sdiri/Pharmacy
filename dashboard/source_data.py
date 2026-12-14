from collections import defaultdict

from .data import _csv_date, _csv_number, _csv_rows, _csv_tables


def _money(value):
    return round(value, 2)


def _clean_filters(filters):
    allowed = {
        "year", "product", "brand", "family", "city", "customer", "weekday",
        "month", "month_name", "sale_type", "movement_type", "movement_direction",
        "supplier",
    }
    return {
        key: str(value).strip()
        for key, value in (filters or {}).items()
        if key in allowed and value and str(value).strip().lower() != "all"
    }


def _is_refund(row):
    return str(row.get("doc", {}).get("IsRefund", "")).strip().lower() == "true"


def _is_walk_in(row):
    return str(row.get("customer", {}).get("IsWalkIn", "")).strip().lower() in {"true", "1", "yes"}


def _date_row(row, tables):
    return tables["dates"].get(row.get("DateKey"), {})


def _sale_matches(row, tables, filters):
    product = row.get("product", {})
    customer = row.get("customer", {})
    full_date = _csv_date(row["date"])
    checks = (
        ("year", str(full_date.year)),
        ("month", row.get("year_month", "")),
        ("month_name", _date_row(row, tables).get("MonthName", "")),
        ("product", product.get("ProductName", "Unknown")),
        ("brand", product.get("Brand", "Unknown")),
        ("family", product.get("Family", "Unknown")),
        ("city", customer.get("City") or "Unknown"),
        ("customer", customer.get("CustomerName", "Unknown")),
        ("weekday", full_date.strftime("%A")),
        ("sale_type", row.get("doc", {}).get("DocTypeName", "Unknown")),
    )
    return all(key not in filters or filters[key] == value for key, value in checks)


def _purchase_matches(row, tables, filters):
    product = row.get("product", {})
    supplier = row.get("supplier", {})
    date = _date_row(row, tables)
    checks = (
        ("year", date.get("Year", "")),
        ("month", date.get("YearMonth", "")),
        ("month_name", date.get("MonthName", "")),
        ("product", product.get("ProductName", "Unknown")),
        ("brand", product.get("Brand", "Unknown")),
        ("family", product.get("Family", "Unknown")),
        ("city", supplier.get("City") or "Unknown"),
        ("supplier", supplier.get("SupplierName", "Unknown")),
    )
    return all(key not in filters or filters[key] == value for key, value in checks)


def _filtered_sales(tables, filters, customers_only=False):
    rows = []
    for row in tables["sales"]:
        if customers_only and (row["CustomerKey"] == "-1" or _is_walk_in(row)):
            continue
        if _sale_matches(row, tables, filters):
            rows.append(row)
    return rows


def _filtered_purchases(tables, filters):
    return [row for row in tables["purchases"] if _purchase_matches(row, tables, filters)]


def _latest_balances(tables):
    latest = {}
    for row in tables["movements"]:
        key = row["ProductKey"]
        marker = (row.get("MovementDateTime", ""), int(row.get("MovementKey", 0)))
        if key not in latest or marker > latest[key][0]:
            latest[key] = (marker, _csv_number(row.get("BalanceAfter")))
    return {key: value for key, (_, value) in latest.items()}


def _unit_costs(tables):
    costs = defaultdict(float)
    quantities = defaultdict(float)
    for row in tables["purchases"]:
        quantity = _csv_number(row.get("Quantity"))
        if quantity and not _is_refund(row):
            costs[row["ProductKey"]] += _csv_number(row.get("TotalHT"))
            quantities[row["ProductKey"]] += quantity
    return {
        key: costs[key] / quantities[key]
        for key in costs
        if quantities[key]
    }


def _short(value, decimals=2):
    value = float(value or 0)
    if abs(value) >= 1000:
        return f"{value / 1000:,.{decimals}f}K"
    return f"{value:,.{decimals}f}"


def _display(value, kind):
    if kind == "money":
        return _short(value, 2)
    if kind == "quantity":
        return _short(value, 0)
    if kind == "quantity2":
        return _short(value, 2)
    if kind == "quantity3":
        return _short(value, 3)
    if kind == "orders":
        return _short(value, 3)
    if kind == "percent":
        return f"{value:,.2f}%"
    if kind == "percent1":
        return f"{value:,.1f}%"
    if kind == "frequency":
        return f"{value:,.2f}"
    if kind == "decimal":
        return f"{value:,.2f}"
    if kind == "stock":
        return _short(value, 2)
    return f"{int(value):,}" if float(value or 0).is_integer() else f"{value:,.2f}"


def _kpi(label, value, kind="count", detail=None):
    return {
        "label": label,
        "value": round(value, 2) if isinstance(value, (int, float)) else value,
        "display": _display(value, kind) if isinstance(value, (int, float)) else value,
        "format": kind,
        "detail": detail,
    }


def _series(rows, label, value, key=None):
    return {
        "labels": [row[label] for row in rows],
        "values": [row[value] for row in rows],
        "keys": [row[key] for row in rows] if key else [row[label] for row in rows],
    }


def _control_options(tables):
    years = sorted({str(row.get("Year", "")) for row in tables["dates"].values() if row.get("Year")})
    products = sorted({
        row["product"].get("ProductName", "Unknown")
        for row in tables["sales"]
        if row["product"].get("ProductName")
    })
    brands = sorted({row.get("Brand", "Unknown") for row in tables["products"].values() if row.get("Brand")})
    families = sorted({row.get("Family", "Unknown") for row in tables["products"].values() if row.get("Family")})
    cities = sorted({
        row.get("City") or "Unknown"
        for row in tables["customers"].values()
        if row.get("CustomerKey") != "-1"
    })
    suppliers = sorted({row.get("SupplierName", "Unknown") for row in tables["suppliers"].values()})
    months = sorted(
        {row.get("MonthName", "") for row in tables["dates"].values() if row.get("MonthName")},
        key=lambda name: next(
            (int(row["Month"]) for row in tables["dates"].values() if row.get("MonthName") == name),
            13,
        ),
    )
    movement_types = sorted({row["MovementType"] for row in _csv_rows("DimMouvment.csv")})
    return {
        "year": years,
        "product": products,
        "brand": brands,
        "family": families,
        "city": cities,
        "supplier": suppliers,
        "month_name": months,
        "movement_type": movement_types,
    }


def _filter_controls(kind, tables, filters):
    options = _control_options(tables)
    specs = {
        "sales": (("year", "Year"), ("product", "Product Name")),
        "products": (("year", "Year"), ("brand", "Brand"), ("family", "Family")),
        "customers": (("city", "City"), ("year", "Year")),
        "inventory": (("month_name", "Month"), ("movement_type", "MovementType")),
        "suppliers": (("supplier", "SupplierName"), ("year", "Year")),
    }[kind]
    controls = []
    for key, label in specs:
        values = options.get(key, [])
        selected = filters.get(key, "")
        if selected and selected not in values:
            values = [*values, selected]
        controls.append({
            "key": key,
            "label": label,
            "value": selected,
            "options": [{"value": "", "label": "All"}] + [
                {"value": value, "label": value} for value in values
            ],
        })
    return controls


def _active_filters(filters):
    labels = {
        "year": "Year", "product": "Product", "brand": "Brand", "family": "Family",
        "city": "City", "customer": "Customer", "weekday": "Weekday", "month": "Month",
        "month_name": "Month", "sale_type": "Sale type", "movement_type": "Movement type",
        "supplier": "Supplier",
    }
    return [{"key": key, "label": labels.get(key, key), "value": value} for key, value in filters.items()]


def _finish(kind, tables, filters, kpis, charts, subtitle):
    titles = {
        "sales": "Sales Dashboard",
        "products": "Products Dashboard",
        "customers": "Customers Dashboard",
        "inventory": "Inventory Dashboard",
        "suppliers": "Suppliers Dashboard",
    }
    return {
        "kind": kind,
        "title": titles[kind],
        "subtitle": subtitle,
        "kpis": kpis,
        "charts": charts,
        "filters": filters,
        "filter_controls": _filter_controls(kind, tables, filters),
        "active_filters": _active_filters(filters),
    }


def _sales_dashboard(tables, filters):
    rows = _filtered_sales(tables, filters)
    by_month = defaultdict(lambda: {"revenue": 0.0, "quantity": 0.0, "orders": set()})
    by_weekday = defaultdict(float)
    by_city = defaultdict(float)
    by_product = defaultdict(lambda: {"revenue": 0.0, "quantity": 0.0})

    for row in rows:
        amount = _csv_number(row.get("TotalHT"))
        quantity = _csv_number(row.get("Quantity"))
        month = by_month[row["year_month"]]
        month["label"] = row["month_label"]
        month["revenue"] += amount
        month["quantity"] += quantity
        month["orders"].add(row["DocumentId"])
        by_weekday[_csv_date(row["date"]).strftime("%A")] += amount
        by_city[row["customer"].get("City") or "Unknown"] += amount
        product = by_product[row["ProductKey"]]
        product["name"] = row["product"].get("ProductName", "Unknown")
        product["revenue"] += amount
        product["quantity"] += quantity

    months = []
    cumulative = 0.0
    for key in sorted(by_month):
        month = by_month[key]
        cumulative += month["revenue"]
        months.append({
            "key": key,
            "label": month["label"],
            "revenue": _money(month["revenue"]),
            "quantity": round(month["quantity"], 2),
            "orders": len(month["orders"]),
            "cumulative": _money(cumulative),
        })

    total = sum(_csv_number(row.get("TotalHT")) for row in rows)
    quantity = sum(_csv_number(row.get("Quantity")) for row in rows)
    tickets = len({row["DocumentId"] for row in rows})
    weekdays = sorted(
        ({"name": name, "value": _money(value)} for name, value in by_weekday.items()),
        key=lambda item: -item["value"],
    )
    cities = sorted(
        ({"name": name, "value": _money(value)} for name, value in by_city.items()),
        key=lambda item: -item["value"],
    )
    products = sorted(
        ({"name": value["name"], "value": _money(value["revenue"])}
         for value in by_product.values()),
        key=lambda item: -item["value"],
    )[:10]

    return _finish(
        "sales", tables, filters,
        [
            _kpi("Revenue (excl. VAT)", total, "money", "monthly"),
            _kpi("Units sold", quantity, "quantity", "products"),
            _kpi("Average basket", total / tickets if tickets else 0, "decimal", "monthly"),
            _kpi("Number of tickets", tickets, "quantity", "monthly"),
        ],
        {
            "weekdays": _series(weekdays, "name", "value"),
            "cumulative": {
                "labels": [row["label"] for row in months],
                "values": [row["cumulative"] for row in months],
                "keys": [row["key"] for row in months],
            },
            "cities": _series(cities, "name", "value"),
            "top_products": _series(products, "name", "value"),
            "monthly": {
                "labels": [row["label"] for row in months],
                "revenue": [row["revenue"] for row in months],
                "quantity": [row["quantity"] for row in months],
                "keys": [row["key"] for row in months],
            },
        },
        "Revenue, sales volume and ticket value",
    )


def _products_dashboard(tables, filters):
    sales = _filtered_sales(tables, filters)
    purchases = [
        row for row in _filtered_purchases(tables, filters)
        if not _is_refund(row)
    ]
    costs = _unit_costs(tables)
    products = defaultdict(lambda: {"revenue": 0.0, "quantity": 0.0, "purchases": 0.0})
    monthly_sales = defaultdict(lambda: {"revenue": 0.0, "quantity": 0.0})
    monthly_purchases = defaultdict(float)
    sale_types = defaultdict(float)

    for row in sales:
        product = products[row["ProductKey"]]
        product["name"] = row["product"].get("ProductName", "Unknown")
        product["family"] = row["product"].get("Family", "Unknown")
        product["brand"] = row["product"].get("Brand", "Unknown")
        product["revenue"] += _csv_number(row.get("TotalHT"))
        product["quantity"] += _csv_number(row.get("Quantity"))
        month = monthly_sales[row["year_month"]]
        month["label"] = row["month_label"]
        month["revenue"] += _csv_number(row.get("TotalHT"))
        month["quantity"] += _csv_number(row.get("Quantity"))
        sale_types[row.get("doc", {}).get("DocTypeName", "Unknown")] += max(
            0, _csv_number(row.get("TotalHT"))
        )

    for row in purchases:
        item = products[row["ProductKey"]]
        if not item.get("name"):
            item["name"] = row["product"].get("ProductName", "Unknown")
            item["family"] = row["product"].get("Family", "Unknown")
            item["brand"] = row["product"].get("Brand", "Unknown")
        item["purchases"] += _csv_number(row.get("Quantity"))
        date = _date_row(row, tables)
        month = date.get("YearMonth", "")
        monthly_purchases[month] += _csv_number(row.get("Quantity"))

    product_rows = []
    for key, item in products.items():
        cost = costs.get(key, 0)
        margin = item["revenue"] - item["quantity"] * cost
        product_rows.append({
            "key": key,
            "name": item["name"],
            "family": item["family"],
            "brand": item["brand"],
            "revenue": _money(item["revenue"]),
            "quantity": round(item["quantity"], 2),
            "purchases": round(item["purchases"], 2),
            "margin": _money(margin),
            "margin_rate": margin / item["revenue"] * 100 if item["revenue"] else 0,
        })

    total_revenue = sum(row["revenue"] for row in product_rows)
    total_margin = sum(row["margin"] for row in product_rows)
    total_quantity = sum(row["quantity"] for row in product_rows)
    balances = _latest_balances(tables)
    current_stock = sum(balances.values())
    months = sorted(set(monthly_sales) | set(monthly_purchases))
    month_labels = {}
    for row in sales:
        month_labels[row["year_month"]] = row["month_label"]
    for row in purchases:
        date = _date_row(row, tables)
        month_labels.setdefault(date.get("YearMonth", ""), date.get("YearMonth", ""))
    monthly = [{
        "key": key,
        "label": month_labels.get(key, key),
        "sales": round(monthly_sales[key]["quantity"], 2),
        "purchases": round(monthly_purchases[key], 2),
        "revenue": _money(monthly_sales[key]["revenue"]),
    } for key in months]
    top = sorted(product_rows, key=lambda row: -row["quantity"])[:10]
    scatter = [
        {"key": row["key"], "name": row["name"], "x": row["quantity"],
         "y": round(row["margin_rate"], 2), "revenue": row["revenue"]}
        for row in product_rows if row["quantity"] or row["revenue"]
    ]
    types = sorted(
        ({"name": name, "value": _money(value)} for name, value in sale_types.items()),
        key=lambda item: -item["value"],
    )

    return _finish(
        "products", tables, filters,
        [
            _kpi("Products Sold", len({row["ProductKey"] for row in sales}), "quantity", "top_products"),
            _kpi("Gross Margin", total_margin, "money", "monthly"),
            _kpi(
                "Margin Rate %",
                total_margin / total_revenue * 100 if total_revenue else 0,
                "percent", "monthly",
            ),
            _kpi("Current Stock", current_stock, "stock", "top_products"),
        ],
        {
            "monthly": {
                "labels": [row["label"] for row in monthly],
                "sales": [row["sales"] for row in monthly],
                "purchases": [row["purchases"] for row in monthly],
                "keys": [row["key"] for row in monthly],
            },
            "quantity_trend": {
                "labels": [row["label"] for row in monthly],
                "values": [row["sales"] for row in monthly],
                "keys": [row["key"] for row in monthly],
            },
            "sale_types": _series(types, "name", "value"),
            "top_products": _series(top, "name", "quantity", "name"),
            "profitability": scatter,
            "center_revenue": _money(total_revenue),
        },
        "Sales volume, purchase quantities and product margin",
    )


def _customers_dashboard(tables, filters):
    sales = [
        row for row in _filtered_sales(tables, filters, customers_only=True)
        if not _is_refund(row)
    ]
    customers = defaultdict(lambda: {"revenue": 0.0, "orders": set(), "last": ""})
    cities = defaultdict(lambda: {"customers": set(), "revenue": 0.0})
    monthly = defaultdict(lambda: {"revenue": 0.0, "orders": set()})
    for row in sales:
        key = row["CustomerKey"]
        customer = customers[key]
        customer["name"] = row["customer"].get("CustomerName", key)
        customer["city"] = row["customer"].get("City") or "Unknown"
        customer["revenue"] += _csv_number(row.get("TotalHT"))
        customer["orders"].add(row["DocumentId"])
        customer["last"] = max(customer["last"], row["date"])
        city = cities[customer["city"]]
        city["customers"].add(key)
        city["revenue"] += _csv_number(row.get("TotalHT"))
        month = monthly[row["year_month"]]
        month["label"] = row["month_label"]
        month["revenue"] += _csv_number(row.get("TotalHT"))
        month["orders"].add(row["DocumentId"])

    customer_rows = [{
        "key": key,
        "name": row["name"],
        "city": row["city"],
        "revenue": _money(row["revenue"]),
        "orders": len(row["orders"]),
        "last": row["last"],
    } for key, row in customers.items()]
    customer_rows.sort(key=lambda row: -row["revenue"])
    city_rows = sorted(
        ({"name": name, "revenue": _money(item["revenue"]), "customers": len(item["customers"])}
         for name, item in cities.items()),
        key=lambda row: -row["revenue"],
    )
    month_rows = [{
        "key": key,
        "label": row["label"],
        "revenue": _money(row["revenue"]),
        "orders": len(row["orders"]),
    } for key, row in sorted(monthly.items())]
    total_revenue = sum(row["revenue"] for row in customer_rows)
    order_count = len({row["DocumentId"] for row in sales})
    count = len(customer_rows)
    return _finish(
        "customers", tables, filters,
        [
            _kpi("Customers", count, "count", "city_revenue"),
            _kpi("Revenue", total_revenue, "money", "city_revenue"),
            _kpi("Purchase Frequency", order_count / count if count else 0, "frequency", "monthly_orders"),
            _kpi("Orders", order_count, "orders", "monthly_orders"),
        ],
        {
            "city_revenue": _series(city_rows, "name", "revenue"),
            "monthly_revenue": {
                "labels": [row["label"] for row in month_rows],
                "values": [row["revenue"] for row in month_rows],
                "keys": [row["key"] for row in month_rows],
            },
            "city_customers": _series(city_rows, "name", "customers"),
            "customer_revenue": _series(customer_rows[:10], "name", "revenue", "name"),
            "monthly_orders": {
                "labels": [row["label"] for row in month_rows],
                "revenue": [row["revenue"] for row in month_rows],
                "orders": [row["orders"] for row in month_rows],
                "keys": [row["key"] for row in month_rows],
            },
        },
        "Customer revenue, purchase frequency and order activity",
    )


def _movement_rows(tables):
    movement_types = {
        row["MovementTypeKey"]: row
        for row in _csv_rows("DimMouvment.csv")
    }
    rows = []
    for row in tables["movements"]:
        date = _date_row(row, tables)
        movement_type = movement_types.get(row.get("MovementTypeKey"), {})
        rows.append({
            **row,
            "year_month": date.get("YearMonth", ""),
            "month_name": date.get("MonthName", ""),
            "year": date.get("Year", ""),
            "type_name": movement_type.get("MovementType", "Unknown"),
            "direction": movement_type.get("Direction", "Adjust"),
            "quantity": _csv_number(row.get("QuantityChange")),
            "balance": _csv_number(row.get("BalanceAfter")),
        })
    return rows


def _inventory_dashboard(tables, filters):
    movements = _movement_rows(tables)
    selected_movements = [
        row for row in movements
        if ("month_name" not in filters or row["month_name"] == filters["month_name"])
        and ("month" not in filters or row["year_month"] == filters["month"])
        and ("movement_type" not in filters or row["type_name"] == filters["movement_type"])
        and ("movement_direction" not in filters or row["direction"] == filters["movement_direction"])
    ]
    all_movements = sorted(
        movements,
        key=lambda row: (row["year_month"], row.get("MovementDateTime", ""), int(row["MovementKey"])),
    )
    latest = {}
    snapshots = []
    cursor = 0
    all_months = sorted({row["year_month"] for row in all_movements if row["year_month"]})
    for month in all_months:
        while cursor < len(all_movements) and all_movements[cursor]["year_month"] == month:
            row = all_movements[cursor]
            latest[row["ProductKey"]] = row
            cursor += 1
        sample = next((row for row in all_movements if row["year_month"] == month), None)
        if sample:
            month_name = sample["month_name"]
            snapshots.append({
                "key": month,
                "label": month,
                "month_name": month_name,
                "stock": round(sum(row["balance"] for row in latest.values()), 2),
                "balances": {key: row["balance"] for key, row in latest.items()},
            })

    shown_snapshots = [
        row for row in snapshots
        if "month_name" not in filters or row["month_name"] == filters["month_name"]
    ]
    if "month" in filters:
        shown_snapshots = [row for row in shown_snapshots if row["key"] == filters["month"]]
    current = shown_snapshots[-1] if shown_snapshots else (snapshots[-1] if snapshots else {
        "stock": 0, "balances": {}, "key": "", "label": "", "month_name": "",
    })

    sales = [
        row for row in tables["sales"]
        if not _is_refund(row) and _sale_matches(row, tables, filters)
    ]
    date_values = [_csv_date(row["date"]) for row in tables["sales"]]
    period_days = max(1, (max(date_values) - min(date_values)).days + 1) if date_values else 1
    daily_sales = defaultdict(float)
    for row in sales:
        daily_sales[row["ProductKey"]] += max(0, _csv_number(row.get("Quantity"))) / period_days
    low_stock = sum(
        1 for key, stock in current["balances"].items()
        if 0 < stock <= daily_sales[key] * 14
    )
    out_of_stock = sum(1 for stock in current["balances"].values() if stock <= 0)

    costs = _unit_costs(tables)
    monthly_flows = defaultdict(lambda: {"in": 0.0, "out": 0.0})
    for row in selected_movements:
        flow = monthly_flows[row["year_month"]]
        if row["direction"] == "In":
            flow["in"] += max(0, row["quantity"])
        elif row["direction"] == "Out":
            flow["out"] += abs(min(0, row["quantity"]))

    stock_values = []
    shortage_rows = []
    for snapshot in shown_snapshots:
        balances = snapshot["balances"]
        value = sum(max(0, stock) * costs.get(key, 0) for key, stock in balances.items())
        stock_values.append(value)
        gap = sum(max(0, daily_sales[key] * 14 - stock) for key, stock in balances.items())
        shortage_rows.append({"label": snapshot["label"], "value": round(gap, 2), "key": snapshot["key"]})
    average_stock_value = sum(stock_values) / len(stock_values) if stock_values else 0
    cogs = sum(
        _csv_number(row.get("Quantity")) * costs.get(row["ProductKey"], 0)
        for row in sales
    )
    turnover = cogs / average_stock_value if average_stock_value else 0

    month_groups = defaultdict(list)
    for snapshot in shown_snapshots:
        month_groups[snapshot["month_name"]].append(snapshot["stock"])
    month_order = {
        row.get("MonthName"): int(row.get("Month", 13))
        for row in tables["dates"].values()
        if row.get("MonthName")
    }
    month_stock = [
        {"name": name, "value": round(sum(values) / len(values), 2)}
        for name, values in month_groups.items()
    ]
    month_stock.sort(key=lambda row: month_order.get(row["name"], 13))

    total_in = sum(value["in"] for value in monthly_flows.values())
    total_out = sum(value["out"] for value in monthly_flows.values())
    flow_months = sorted(monthly_flows)
    flow_rows = [{
        "key": month,
        "in": round(monthly_flows[month]["in"], 2),
        "out": round(monthly_flows[month]["out"], 2),
        "turnover": round(
            sum(
                _csv_number(row.get("Quantity")) * costs.get(row["ProductKey"], 0)
                for row in sales if row["year_month"] == month
            ) / max(
                1,
                sum(max(0, stock) * costs.get(key, 0) for key, stock in next(
                    (snapshot["balances"].items() for snapshot in shown_snapshots if snapshot["key"] == month),
                    [],
                )),
            ),
            2,
        ),
    } for month in flow_months]
    center = round(total_in + total_out, 2)

    return _finish(
        "inventory", tables, filters,
        [
            _kpi("Current Stock", current["stock"], "stock", "yearmonth_stock"),
            _kpi("Out of Stock Count", out_of_stock, "quantity3", "month_stock"),
            _kpi("Low Stock Count", low_stock, "count", "shortage_gap"),
            _kpi("Inventory Turnover", turnover, "decimal", "stock_turnover"),
        ],
        {
            "month_stock": _series(month_stock, "name", "value"),
            "yearmonth_stock": {
                "labels": [row["label"] for row in shown_snapshots],
                "values": [row["stock"] for row in shown_snapshots],
                "keys": [row["key"] for row in shown_snapshots],
            },
            "stock_flow": {
                "labels": ["Stock In", "Stock Out"],
                "values": [round(total_in, 2), round(total_out, 2)],
                "keys": ["In", "Out"],
                "center": center,
            },
            "shortage_gap": {
                "labels": [row["label"] for row in shortage_rows],
                "values": [row["value"] for row in shortage_rows],
                "keys": [row["key"] for row in shortage_rows],
            },
            "stock_turnover": {
                "labels": [row["key"] for row in flow_rows],
                "stock_in": [row["in"] for row in flow_rows],
                "stock_out": [row["out"] for row in flow_rows],
                "turnover": [row["turnover"] for row in flow_rows],
                "keys": [row["key"] for row in flow_rows],
            },
        },
        "Stock balances and stock movement history",
    )


def _suppliers_dashboard(tables, filters):
    purchases = [
        row for row in _filtered_purchases(tables, filters)
        if not _is_refund(row)
    ]
    grouped = defaultdict(lambda: {"volume": 0.0, "quantity": 0.0, "products": set(), "city": "Unknown"})
    monthly = defaultdict(lambda: {"volume": 0.0, "quantity": 0.0})
    for row in purchases:
        name = row["supplier"].get("SupplierName", "Unknown")
        supplier = grouped[name]
        supplier["city"] = row["supplier"].get("City") or "Unknown"
        supplier["volume"] += _csv_number(row.get("TotalHT"))
        supplier["quantity"] += _csv_number(row.get("Quantity"))
        supplier["products"].add(row["ProductKey"])
        date = _date_row(row, tables)
        month = monthly[date.get("YearMonth", "")]
        month["label"] = date.get("YearMonth", "")
        month["volume"] += _csv_number(row.get("TotalHT"))
        month["quantity"] += _csv_number(row.get("Quantity"))

    rows = [{
        "name": name,
        "city": item["city"],
        "volume": _money(item["volume"]),
        "quantity": round(item["quantity"], 2),
        "products": len(item["products"]),
    } for name, item in grouped.items()]
    rows.sort(key=lambda row: -row["volume"])
    total_volume = sum(row["volume"] for row in rows)
    total_quantity = sum(row["quantity"] for row in rows)
    product_keys = {
        row["ProductKey"] for row in purchases
    }
    latest = _latest_balances(tables)
    available = sum(1 for key in product_keys if latest.get(key, 0) > 0)
    availability = available / len(product_keys) * 100 if product_keys else 0
    city_volume = defaultdict(float)
    for name, item in grouped.items():
        city_volume[item["city"]] += item["volume"]
    city_rows = sorted(
        ({"name": name, "value": _money(value)} for name, value in city_volume.items()),
        key=lambda item: -item["value"],
    )
    months = sorted(monthly)
    cumulative = 0.0
    cumulative_rows = []
    for month in months:
        cumulative += monthly[month]["volume"]
        cumulative_rows.append({"label": month, "key": month, "value": _money(cumulative)})

    supplier_count = len({
        row["SupplierKey"] for row in purchases if row["SupplierKey"] not in {"-1", "0", ""}
    })
    return _finish(
        "suppliers", tables, filters,
        [
            _kpi("Suppliers", supplier_count, "count", "top_suppliers"),
            _kpi("Supplied Volume", total_volume, "money", "city_volume"),
            _kpi("Supplied Quantity", total_quantity, "quantity2", "monthly_volume"),
            _kpi("Products", len(product_keys), "quantity3", "top_suppliers"),
            _kpi("Availability Rate", availability, "percent1", "top_suppliers"),
        ],
        {
            "city_volume": _series(city_rows, "name", "value"),
            "cumulative_volume": {
                "labels": [row["label"] for row in cumulative_rows],
                "values": [row["value"] for row in cumulative_rows],
                "keys": [row["key"] for row in cumulative_rows],
            },
            "monthly_volume": {
                "labels": [monthly[key]["label"] for key in months],
                "volume": [_money(monthly[key]["volume"]) for key in months],
                "quantity": [round(monthly[key]["quantity"], 2) for key in months],
                "keys": months,
            },
            "top_suppliers": _series(rows[:10], "name", "volume"),
        },
        "Supplier purchasing volume, product availability and coverage",
    )


def dashboard_context(name, filters=None):
    if name not in {"sales", "products", "customers", "inventory", "suppliers"}:
        raise ValueError(f"Unknown analytics dashboard: {name}")
    tables = _csv_tables()
    selected = _clean_filters(filters)
    builders = {
        "sales": _sales_dashboard,
        "products": _products_dashboard,
        "customers": _customers_dashboard,
        "inventory": _inventory_dashboard,
        "suppliers": _suppliers_dashboard,
    }
    return builders[name](tables, selected)
