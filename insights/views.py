import csv
from datetime import datetime

from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET, require_POST

from . import service


def _int(value, default, lo, hi):
    try:
        return min(max(int(value), lo), hi)
    except (TypeError, ValueError):
        return default


def ai_lab(request):
    service.ensure_fresh()
    res = service.load_results()
    return render(request, "insights/ai_lab.html", {
        "page": "ai_lab", "title": "AI Lab", "subtitle": "Sales forecast, stock alerts and smart suggestions", "results": res,
        "status": service.status()})


@require_GET
def status(request):
    return JsonResponse(service.status())


@require_POST
def retrain(request):
    started = service.ensure_fresh(force=True)
    return JsonResponse({"started": started, **service.status()})


@require_GET
def reorder_csv(request):
    """Auto-generated purchase list: every product that is out / at risk, with a suggested quantity and its usual supplier."""
    res = service.load_results()
    lead, cover = _int(request.GET.get("lead"), 7, 0, 60), _int(request.GET.get("cover"), 14, 1, 120)
    level = request.GET.get("level", "risk")
    only_supplier = request.GET.get("supplier")
    wanted = {"out", "high"} if level == "risk" else {"out", "high", "medium"}
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="reorder_list_{datetime.now():%Y%m%d}.csv"'
    response.write("\ufeff")
    w = csv.writer(response, delimiter=";")
    w.writerow(["Supplier", "Product", "Product key", "Stock now", "Daily demand", "Chance of running out", "Status", "Suggested quantity", "Unit cost (excl. VAT)", "Estimated cost"])
    rows = []
    for p in (res["stockout"]["products"] if res else []):
        if p["level"] not in wanted:
            continue
        if only_supplier is not None and (p["supplier"] or "— no supplier on record —") != only_supplier:
            continue
        q = service.reorder_qty(p, lead, cover)
        if q > 0:
            cost = p.get("cost") or 0
            rows.append((p["supplier"] or "— no supplier on record —", p["name"], p["key"], p["balance"], p["daily"], p["prob"], {"out": "Out of stock", "high": "Very likely to run out", "medium": "Worth watching", "low": "OK"}.get(p["level"], p["level"]), q, cost, round(q * cost, 2)))
    for r in sorted(rows, key=lambda r: (r[0], -r[7])):
        w.writerow(r)
    return response
