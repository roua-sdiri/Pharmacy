from django.http import Http404, JsonResponse
from django.shortcuts import render
from django.conf import settings
from . import data
from .source_data import dashboard_context

PAGES = {
    "cover": ("Pharmacy Analytics", "Sales, stock and customers, all in one place."),
    "sales": ("Sales", "Revenue, quantity and margin"),
    "stock": ("Stock", "Levels, risk of stockout and suppliers"),
    "customers": ("Customers", "Segments from RFM clustering"),
    "anomalies": ("Anomalies", "Unusual buying behaviour found by DBSCAN"),
}

def page(request, name):
    title, subtitle = PAGES[name]
    return render(request, f"dashboard/{name}.html",
                  {"page": name, "title": title, "subtitle": subtitle, "mode": data.MODE, "live": data.LIVE})

def power_bi(request):
    return render(request, "dashboard/power_bi.html", {
        "page": "power_bi",
        "title": "Power BI",
        "subtitle": "Interactive business intelligence report",
        "embed_url": settings.POWERBI_PUBLIC_EMBED_URL,
        "report_url": "https://app.powerbi.com/groups/me/reports/fab85605-9e66-4cdd-a068-be11dd53904d/22cf4f293340d5461cb9?experience=power-bi",
    })

def analytics(request, name):
    if name not in ("sales", "customers", "inventory", "suppliers", "products"):
        raise Http404
    context = dashboard_context(name, request.GET.dict())
    context["page"] = f"analytics_{name}"
    return render(request, "dashboard/analytics.html", context)

def analytics_api(request, name):
    if name not in ("sales", "customers", "inventory", "suppliers", "products"):
        raise Http404
    try:
        context = dashboard_context(name, request.GET.dict())
        context.pop("filter_controls", None)
        return JsonResponse(context, safe=True)
    except Exception as exc:
        return JsonResponse({"error": f"{type(exc).__name__}: {exc}"}, status=500)

def api(request, name):
    if name not in ("sales", "stock", "customers", "anomalies"):
        raise Http404
    try:
        months = min(max(int(request.GET.get("months", 12)), 1), 60)
    except ValueError:
        months = 12
    category = request.GET.get("category") or None
    try:
        return JsonResponse(data.get(name, months, category))
    except Exception as exc:  # shown as a banner in the page
        return JsonResponse({"error": f"{type(exc).__name__}: {exc}"}, status=500)
