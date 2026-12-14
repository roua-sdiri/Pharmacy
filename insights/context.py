from . import service


def ai_context(request):
    """Makes the latest AI results available to every template (bell, home page) and keeps them fresh automatically."""
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated or request.path.startswith("/static/"):
        return {}
    service.ensure_fresh()                         # no-op unless data changed / never trained
    res = service.load_results()
    if not res:
        return {"ai": None, "ai_status": service.status()}
    urgent, total = service.urgent_products(res)
    return {"ai": res, "ai_urgent": urgent, "ai_urgent_total": total, "ai_status": service.status()}
